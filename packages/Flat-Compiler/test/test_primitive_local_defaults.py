"""Source-local defaults must survive lowering, not just bootstrap compilation."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
COUNTER = '''package sample
class Counter {
    public static visit(Int limit) -> Int {
        var Int index
        var Int result
        while (index < limit) {
            var Int step
            step++
            result = result * 10 + index + step
            index++
        }
        return result
    }
}
'''
MAIN = '''package sample
class Main {
    public static main() {
        var Int i
        var Bool flag
        var Byte b
        var Short s
        var Long l
        var Float f
        var Double d
        var Char c
        var UInt u
        var ULong ul
        var Int explicit = 17
        let visits = Counter.visit(3)
        external js {
            console.log(#{i}, #{flag}, #{b}, #{s}, #{l}, #{f}, #{d}, #{c}.charCodeAt(0));
            console.log(#{u}, #{ul}, #{explicit}, #{visits});
        }
    }
}
'''


class PrimitiveLocalDefaults(unittest.TestCase):
    def check(self, source=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            main, counter = Path(tmp) / 'Main.flat', Path(tmp) / 'Counter.flat'
            main.write_text(source)
            counter.write_text(COUNTER)
            for i, order in enumerate(((main, counter), (counter, main))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'sample/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         '0 false 0 0 0 0 0 0\n0 0 17 123\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    if isinstance(error, str):
                        self.assertFalse(report['complete'])
                        self.assertIn(error, report['terminalFailure'])
                        continue
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], error[0])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error[1])

    def test_defaults(self):
        self.check()

    def test_invalid(self):
        self.check(MAIN.replace('var Int i', 'var i'), 'Primitive local syntax requires name and initializer or explicit type')
        self.check(MAIN.replace('var Int i', 'var Int i = true'),
                   ('binding.local-initializer-type', (4, 9, 4, 25)))


if __name__ == '__main__':
    unittest.main()
