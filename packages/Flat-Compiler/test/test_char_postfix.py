"""Exercise Char postfix setup through the public compiler and Node."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TRACE = '''package probe
class Trace {
    public static read(Char letter) -> Int {
        external js { console.log(#{letter}); }
        return (Int)letter
    }
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        var Char c = 'A'
        let sum = (c++) + 1
        let right = Trace.read(c) + (c--)
        let left = (c++) + Trace.read(c)
        let skip = false && ((c++) == 'B')
        let take = true && ((c++) == 'B')
        let stop = true || ((c--) == 'C')
        external js { console.log(#{sum}, #{right}, #{left}, #{skip}, #{take}, #{stop}, #{c}); }
    }
}
'''


class CharPostfixTests(unittest.TestCase):
    def check_orders(self, source, failure=None):
        with tempfile.TemporaryDirectory() as tmp:
            main, trace = Path(tmp) / 'Main.flat', Path(tmp) / 'Trace.flat'
            main.write_text(source)
            trace.write_text(TRACE)
            for i, order in enumerate(((main, trace), (trace, main))):
                with self.subTest(first=order[0].name, failure=failure):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    report, = (json.loads(line) for line in log.splitlines()
                               if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertFalse(report['cancelled'])
                    self.assertTrue(report['cleanupSettled'])
                    if failure:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        self.assertFalse(report['complete'])
                        self.assertEqual(report['diagnosticCount'], 1)
                        self.assertEqual(report['terminalFailure'],
                                         f"Failed to compile package '{out.name}': Method Main.main token 5: {failure}")
                        continue
                    self.assertEqual(result.returncode, 0, log)
                    self.assertTrue(report['complete'])
                    self.assertEqual(report['diagnosticCount'], 0)
                    run = subprocess.run(['node', out], text=True, capture_output=True, timeout=10)
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertEqual(run.stdout, 'B\nB\n66 132 131 false true true C\n')

    def test_operand_order_and_short_circuit(self):
        self.check_orders(MAIN)

    def test_invalid_postfix_never_emits(self):
        self.check_orders(MAIN.replace('var Char', 'let Char'), 'Postfix update requires mutable local')
        self.check_orders(MAIN.replace("var Char c = 'A'", 'var Bool c = true'),
                          'Postfix update requires a numeric local or field at 20')
        self.check_orders(MAIN.replace('(c++) + 1', '(missing++) + 1'), "Unknown postfix update local 'missing'")


if __name__ == '__main__':
    unittest.main()
