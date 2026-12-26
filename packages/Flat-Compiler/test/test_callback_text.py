"""Declared String callbacks wrap source text, not arbitrary native storage."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_structured_returns as returns

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
STRING = '''package flat
class String { public construct(native String text) { external js { console.log(#{text}); } } }
'''
MAIN = '''package flat
class Main {
    public format(fn(Int x) -> String) -> String { return fn(7) }
    static add(Int x, Int y) -> Int { return x + y }
    public first(Int extra) -> String {
        return format({ "a=#{add(_, extra)}" })
    }
    public second(Int extra) -> String {
        return format((n) => { return "b=#{n + extra}"; })
    }
    public static main() { Main().first(2); Main().second(2) }
}
'''


class CallbackText(unittest.TestCase):
    def check(self, main=MAIN, error=None, output='a=9\nb=9\n', code='type.callback-return'):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'String.flat'
            src.write_text(main)
            ext.write_text(STRING)
            for i, order in enumerate(((src, ext), (ext, src))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'flat/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         output)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], code)
                    self.assertIn('Callback return type mismatch' if code == 'type.callback-return' else "'map'", record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error)

    def test_interpolation(self):
        self.check()

    def test_bad_results(self):
        self.check(MAIN.replace('"a=#{add(_, extra)}"', 'false'), (6, 25, 6, 30))
        self.check(MAIN.replace('"b=#{n + extra}"', '42'), (9, 39, 9, 41))

    def test_generic_block(self):
        source = '''package flat
class Main {
    public map<R>(fn(Int x) -> R, Int value) -> R { return fn(value) }
    public run(String other, Int value, native String raw) -> String {
        return this.map((n) => { if (n > 0) return "n=#{n}"; return other; }, value)
    }
    public static main() {
        let other = String("other")
        let owner = Main()
        let a = owner.run(other, 7, "raw")
        let b = owner.run(other, 0, "raw")
        external js { console.log(#{a} !== #{other}, #{b} === #{other}); }
    }
}
'''
        self.check(source, output='other\nn=7\ntrue true\n')
        for bad in ('raw', 'false'):
            invalid = source.replace('"n=#{n}"', bad)
            self.check(invalid, (5, 16, 5, len(invalid.splitlines()[4]) + 1), code='type.call-no-match')


DELIMITERS = '''package probe
import flat/String
class Main {
    public static defaultExpressionEnd(Int cursor, fail(String message, Int position)) -> Int {
        if (cursor == 1) fail("Mismatched default expression delimiter", cursor)
        if (cursor == 2) fail("Unclosed default expression delimiter", cursor)
        return cursor
    }
    public static main() {
        defaultExpressionEnd(0, (message, position) => { external js { console.log(#{position}); } })
        defaultExpressionEnd(1, (message, position) => { external js { console.log(#{position}); } })
        defaultExpressionEnd(2, (message, position) => { external js { console.log(#{position}); } })
    }
}
'''


class CallbackInputs(unittest.TestCase):
    def test_default_delimiters(self):
        returns.StructuredReturns.check(self, DELIMITERS, dict(String=STRING),
            'Mismatched default expression delimiter\n1\nUnclosed default expression delimiter\n2\n')

    def test_preserve_declared_identity(self):
        source = '''package probe
import flat/String
class Main {
    static pass(String value, accept(String text) -> String) -> String => accept(value)
    public static main() {
        let text = String("input")
        let result = pass(text, item => item)
        external js { console.log(#{text} === #{result}); }
    }
}
'''
        returns.StructuredReturns.check(self, source, dict(String=STRING), 'input\ntrue\n')

    def test_native_and_unrelated_inputs(self):
        for argument in ['raw', 'false']:
            source = '''package probe
import flat/String
class Main {
    public static report(native String raw, fail(String message)) {
        if (true) fail(ARG)
    }
    public static main() {}
}
'''.replace('ARG', argument)
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'String.flat')
                main.write_text(source)
                model.write_text(STRING)
                for order in [(main, model), (model, main)]:
                    with self.subTest(argument=argument, first=order[0].name):
                        output = Path(tmp, 'out.js')
                        result = subprocess.run(['node', CLI, *order, '-target', 'es6',
                                                 '-main', 'probe/Main', '-o', output], cwd=tmp,
                                                capture_output=True, text=True, timeout=60)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(output.exists())
                        self.assertIn('Method Main.report token 9: Callback argument 0 cannot convert', result.stdout + result.stderr)
