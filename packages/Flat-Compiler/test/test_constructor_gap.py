"""Exercise sparse named constructor arguments through the public driver."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
FIXTURE = PACKAGE / 'test-fixtures/constructor-gap'
COMPILER = Path(os.environ.get('FLATC_SCRIPT', PACKAGE / 'dist/es6/index.js')).resolve()


class ConstructorGapTests(unittest.TestCase):
    def check_program(self, original='', replacement='', diagnostic=None):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            source = (FIXTURE / 'Main.flat').read_text()
            if original:
                self.assertEqual(source.count(original), 1)
                source = source.replace(original, replacement)
            main.write_text(source)
            owner = FIXTURE / 'Record.flat'
            for i, inputs in enumerate(((owner, main), (main, owner))):
                output = Path(tmp) / f'main{i}.js'
                result = subprocess.run(['node', COMPILER, *inputs, '-target', 'es6',
                                         '-main', 'probe/Main', '-o', output], cwd=tmp,
                                        capture_output=True, text=True, timeout=30)
                if diagnostic:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(diagnostic, result.stderr + result.stdout)
                    self.assertFalse(output.exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                    run = subprocess.run(['node', output], cwd=tmp, check=True,
                                         capture_output=True, text=True, timeout=10)
                    self.assertEqual(run.stdout, '1\n3\n2\n1 1 2 3\n')

    def test_skipped_default_reads_first_operand_once(self):
        self.check_program()

    def test_invalid_slots(self):
        for old, new in [('mark(1), ', ''), ('middle:', 'last:'), ('last:', 'missing:'),
                         ('last: mark(3)', 'last: false')]:
            with self.subTest(new=new):
                self.check_program(old, new, "Duplicate named argument" if new == "last:" else "No overload of 'Record'")


if __name__ == '__main__':
    unittest.main()
