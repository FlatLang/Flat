"""Canonical String concatenation formats missing text without relaxing calls."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_guard_write
from test_constructor_text import STRING
from test_interpolated_constructor import PLUS

MAIN = '''package probe
class Main {
    public static left() -> String {
        external js { console.log("left"); }
        return "failure: "
    }
    public static read(String? message) -> String? {
        external js { console.log("read"); }
        return message
    }
    public static report(String? message) {
        let result = left() + read(message)
        external js { console.log(#{result.text}); }
    }
    public static main() {
        report("boom")
        report(null)
    }
}
'''


class NullablePlus(unittest.TestCase):
    def test_effects(self):
        test_guard_write.GuardWrite.check(self, MAIN, support=STRING, extra=[PLUS],
            expected='left\nread\nfailure: boom\nleft\nread\nfailure: null\n')
        reverse = MAIN.replace('left() + read(message)', 'read(message) + left()')
        test_guard_write.GuardWrite.check(self, reverse, support=STRING, extra=[PLUS],
            expected='read\nleft\nboomfailure: \nread\nleft\nnullfailure: \n')

    def test_direct_overload(self):
        overloaded = STRING.replace('    public plus', '''    public plus(String? other) -> String { return "direct" }
    public plus''')
        test_guard_write.GuardWrite.check(self, MAIN, support=overloaded, extra=[PLUS],
            expected='left\nread\ndirect\nleft\nread\ndirect\n')

    def test_required_call_and_nontext_remain_strict(self):
        source = '''package probe
class Other {}
class Main {
    public static join(String prefix, TYPE value) -> String { return EXPR; }
    public static main() {}
}
'''
        direct = source.replace('TYPE', 'String?').replace('EXPR', 'prefix.plus(value)')
        test_guard_write.GuardWrite.check(self, direct,
            ('type.call-no-match', "No overload of 'plus'", (4, 73, 4, 79), (24, 25)), support=STRING, extra=[PLUS])
        missing = 'String addition requires a declared text conversion contract'
        wrong = 'String addition requires one canonical flat/primitive/number/Int.toString scalar contract'
        for kind, declaration, reason in (
                ('Int?', None, missing), ('Other?', None, missing), ('native String?', None, missing),
                ('Int?', INT[1].replace('toString(Int value)', 'toString(Long value)'), wrong),
                ('Int?', INT[1].replace('flat/primitive/number', 'probe'), missing)):

            main = source.replace('TYPE', kind).replace('EXPR', 'prefix + value')
            with tempfile.TemporaryDirectory() as tmp:
                files = [Path(tmp, name) for name in ('Main.flat', 'String.flat', PLUS[0])]
                for path, body in zip(files, (main, STRING, PLUS[1])):
                    path.write_text(body)
                if declaration:
                    files.append(Path(tmp, 'Int.flat'))
                    files[-1].write_text(declaration)
                for order in (files, files[::-1]):
                    with self.subTest(kind=kind, first=order[0].name):
                        out = order[0].with_suffix('.js')
                        run = subprocess.run(['node', test_guard_write.CLI, *order, '-target', 'es6',
                                              '-main', 'probe/Main', '-o', out], cwd=tmp, text=True,
                                             capture_output=True, timeout=60)
                        self.assertEqual(run.returncode, 1)
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in (run.stdout + run.stderr).splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['cleanupSettled'])
                        self.assertEqual(report['diagnosticCount'], 1)
                        self.assertEqual(report['records'], [])
                        self.assertEqual(report['terminalFailure'],
                                         f"Failed to compile package '{out.name}': Method Main.join token 9: {reason}")


INT = ('Int.flat', '''package flat/primitive/number
class Int {
    public static toString(Int value) -> String {
        native var String raw
        external js { console.log("format", #{value}); #{raw} = "[" + #{value} + "]"; }
        return String(raw)
    }
}
''')
SCALAR = MAIN.replace('String? message', 'Int? message').replace('-> String?', '-> Int?').replace('report("boom")', 'report(0)')


class NullableScalarPlus(unittest.TestCase):
    check = test_guard_write.GuardWrite.check

    def test_scalar_effects(self):
        traced = STRING.replace('this.text = value', '''this.text = value
        external js { if (#{value} === "null") console.log("absent"); }''')
        self.check(SCALAR, support=traced, extra=[PLUS, INT],
                   expected='left\nread\nformat 0\nfailure: [0]\nleft\nread\nabsent\nfailure: null\n')
        reverse = SCALAR.replace('left() + read(message)', 'read(message) + left()')
        self.check(reverse, support=traced, extra=[PLUS, INT],
                   expected='read\nformat 0\nleft\n[0]failure: \nread\nabsent\nleft\nnullfailure: \n')

    def test_scalar_overload(self):
        direct = STRING.replace('    public plus', '''    public plus(Int? other) -> String { return "direct" }
    public plus''')
        self.check(SCALAR, support=direct, extra=[PLUS, INT], expected='left\nread\ndirect\nleft\nread\ndirect\n')
