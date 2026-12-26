"""Exercise Core's scalar Bool contract before binding the wrapper body."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_guard_write
from test_constructor_text import ROOT, STRING
from test_interpolated_constructor import PLUS

BOOL = ROOT / 'Flat-Core/src/flat/primitive/Bool.flat'
METHOD = next(line for line in BOOL.read_text().splitlines() if 'public static toString(' in line)
WRAPPER = 'package flat/primitive\nclass Bool extends Primitive {\n' + METHOD + '\n}\nclass Primitive {}\n'
MAIN = '''package probe
class Main {
    public static read(Bool flag) -> Bool {
        external js { console.log("read"); }
        return flag
    }
    public static report(Bool flag) {
        let String prefix = "; ownerGeneric="
        let result = prefix + read(flag)
        external js { console.log(#{result.text}); }
    }
    public static main() {
        report(false)
        report(true)
    }
}
'''


class BoolText(unittest.TestCase):
    def test_core_contract(self):
        test_guard_write.GuardWrite.check(self, MAIN, support=STRING,
            extra=[PLUS, ('Bool.flat', WRAPPER)],
            expected='read\n; ownerGeneric=false\nread\n; ownerGeneric=true\n')

    def test_nullable_core_contract(self):
        main = MAIN.replace('report(Bool flag)', 'report(Bool? flag)').replace('report(true)',
            'report(true)\n        report(null)')
        direct = main.replace('read(flag)', 'flag')
        test_guard_write.GuardWrite.check(self, direct, support=STRING, extra=[PLUS, ('Bool.flat', WRAPPER)],
            expected='; ownerGeneric=false\n; ownerGeneric=true\n; ownerGeneric=null\n')

        # Both operands run once, but only present values reach the scalar formatter.
        traced = main.replace('read(Bool flag) -> Bool', 'read(Bool? flag) -> Bool?')
        traced = traced.replace('        let String prefix = "; ownerGeneric="\n', '')
        traced = traced.replace('prefix + read(flag)', 'left() + read(flag)').replace('class Main {', '''class Main {
    public static left() -> String {
        external js { console.log("left"); }
        return "; ownerGeneric="
    }''')
        formatter = METHOD.replace('=>', '''{
        external js { console.log("format", #{value}); }
        return''') + '\n    }'
        test_guard_write.GuardWrite.check(self, traced, support=STRING,
            extra=[PLUS, ('Bool.flat', WRAPPER.replace(METHOD, formatter))],
            expected='left\nread\nformat false\n; ownerGeneric=false\n'
                     'left\nread\nformat true\n; ownerGeneric=true\nleft\nread\n; ownerGeneric=null\n')

    def test_unrelated_wrapper_and_nullable_operand(self):
        unrelated = WRAPPER.replace('flat/primitive', 'other')
        contract = 'one canonical flat/primitive/Bool.toString scalar contract'
        for case, wrapper, operand, reason in (
            ('unrelated', unrelated, 'Bool', 'one canonical flat/primitive/Bool declaration'),
            ('nullable unrelated', unrelated, 'Bool?', 'a declared text conversion contract'),
            ('missing', WRAPPER.replace(METHOD, ''), 'Bool?', contract),
            ('wrong parameter', WRAPPER.replace('toString(Bool value)', 'toString(Bool? value)'), 'Bool?', contract),
        ):
            main = MAIN.replace('read(flag)', 'flag').replace('report(Bool flag)', f'report({operand} flag)')
            with tempfile.TemporaryDirectory() as tmp:
                files = []
                for name, source in [('Main.flat', main), ('String.flat', STRING), PLUS, ('Bool.flat', wrapper)]:
                    files.append(Path(tmp, name))
                    files[-1].write_text(source)
                for order in (files, files[::-1]):
                    with self.subTest(case=case, operand=operand, first=order[0].name):
                        out = order[0].with_suffix('.js')
                        run = subprocess.run(['node', test_guard_write.CLI, *order, '-target', 'es6',
                                              '-main', 'probe/Main', '-o', out], cwd=tmp, text=True,
                                             capture_output=True, timeout=60)
                        self.assertEqual(run.returncode, 1)
                        self.assertFalse(out.exists())
                        self.assertEqual(set(Path(tmp).iterdir()), set(files))
                        report, = (json.loads(line) for line in (run.stdout + run.stderr).splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['cleanupSettled'])
                        self.assertFalse(report['cancelled'])
                        self.assertEqual(report['diagnosticCount'], 1)
                        self.assertEqual(report['records'], [])
                        self.assertEqual(report['terminalFailure'],
                            f"Failed to compile package '{out.name}': Method Main.report token 23: "
                            f"String addition requires {reason}")
