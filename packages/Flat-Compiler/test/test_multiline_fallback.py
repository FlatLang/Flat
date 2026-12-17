"""Compile multiline null fallback with public flatc; observe effects under Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Item {
    construct(visible Int code) {}
    finish() -> Item { external js { process.stdout.write('F'); } return this; }
}
class Main {
    public static read(Item? input) -> Item? {
        external js { process.stdout.write('L'); }
        return input
    }
    public static make() -> Item {
        external js { process.stdout.write('R'); }
        return Item(9)
    }
    public static choose(Item? input) -> Int {
        let selected = Main.read(input) ?:
            Main.make()
                .finish()
        return selected.code
    }
    public static main() {
        let first = Main.choose(Item(7))
        let second = Main.choose(null)
        external js { console.log(#{first}, #{second}); }
    }
}
'''


class MultilineFallback(unittest.TestCase):
    def probe(self, source, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(source)
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', COMPILER, src, '-target', 'es6', '-main',
                                     'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                    text=True, timeout=30)
            log = (result.stdout + result.stderr)[-1300:]
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, log)
                self.assertFalse(out.exists())
                return
            self.assertEqual(result.returncode, 0, log)
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                             'LLRF7 9\n')

    def test_single_evaluation_and_lazy_projection(self):
        self.probe(SOURCE)

    def test_invalid_operands(self):
        for operand, error in [(';', 'Expected primitive expression'),
                               ('true', 'compatible operands')]:
            with self.subTest(operand=operand):
                self.probe(SOURCE.replace('Main.make()\n                .finish()', operand), error)
