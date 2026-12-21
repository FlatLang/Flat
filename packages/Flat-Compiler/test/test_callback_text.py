"""Declared String callbacks wrap source text, not arbitrary native storage."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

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
