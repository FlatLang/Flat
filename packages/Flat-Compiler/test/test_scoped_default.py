"""Interior defaults in a named call bound from a control-flow scope."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI

MODEL = '''package probe
class Worker {
    public sum(Int first, Int middle = 7, Int last = 1) -> Int { return first + middle + last }
    public run(Bool enabled) -> Int {
        if (enabled) {
            let result = sum(30, last: 5)
            return result
        }
        return 0
    }
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let result = Worker().run(true)
        external { console.log(#{result}); }
    }
}
'''


class ScopedDefault(unittest.TestCase):
    def test_dependent(self):
        dependent = MODEL.replace('middle = 7', 'middle = first')
        self.check(dependent, None, '65\n')
        effect = dependent.replace('public sum', 'public input() -> Int { external { console.log("input"); } return 30 }\n    public sum')
        self.check(effect.replace('sum(30,', 'sum(input(),'), None, 'input\n65\n')

    def test_interior(self):
        for source, error in [(MODEL, None), (MODEL.replace('middle = 7', 'middle'), "Missing named argument 'middle'"),
                              (MODEL.replace('last: 5', 'other: 5'), "Mixed call 'sum' requires one named target")]:
            self.check(source, error)

    def check(self, source, error, expected='42\n'):
        with tempfile.TemporaryDirectory() as tmp:
            main, worker = Path(tmp, 'Main.flat'), Path(tmp, 'Worker.flat')
            main.write_text(MAIN)
            worker.write_text(source)
            for first, second in ((main, worker), (worker, main)):
                with self.subTest(first=first.name, error=error):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = run.stdout + run.stderr
                    if error:
                        self.assertNotEqual(run.returncode, 0)
                        self.assertIn(error, log)
                        self.assertNotIn('TypeError:', log)
                        self.assertFalse(out.exists())
                    else:
                        self.assertEqual(run.returncode, 0, log[-1300:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)
