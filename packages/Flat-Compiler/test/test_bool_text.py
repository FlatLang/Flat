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

    def test_unrelated_wrapper_and_nullable_operand(self):
        for wrapper, operand, reason in (
            (WRAPPER.replace('flat/primitive', 'other'), 'Bool', 'one canonical flat/primitive/Bool declaration'),
            (WRAPPER, 'Bool?', 'a declared text conversion contract'),
        ):
            main = MAIN.replace('read(flag)', 'flag').replace('report(Bool flag)', f'report({operand} flag)')
            with tempfile.TemporaryDirectory() as tmp:
                files = []
                for name, source in [('Main.flat', main), ('String.flat', STRING), PLUS, ('Bool.flat', wrapper)]:
                    files.append(Path(tmp, name))
                    files[-1].write_text(source)
                for order in (files, files[::-1]):
                    with self.subTest(operand=operand, first=order[0].name):
                        out = order[0].with_suffix('.js')
                        run = subprocess.run(['node', test_guard_write.CLI, *order, '-target', 'es6',
                                              '-main', 'probe/Main', '-o', out], cwd=tmp, text=True,
                                             capture_output=True, timeout=60)
                        self.assertEqual(run.returncode, 1)
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in (run.stdout + run.stderr).splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['cleanupSettled'])
                        self.assertIn('String addition requires ' + reason, report['terminalFailure'])
