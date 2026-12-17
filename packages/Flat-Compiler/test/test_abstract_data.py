"""Exercise the field constructor and abstract contract through public flatc."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SOURCE = PACKAGE / 'test-fixtures/abstract-data/Main.flat'


class AbstractDataTests(unittest.TestCase):
    def test_inherited_storage_and_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'main.js'
            command = ['node', PACKAGE / 'dist/es6/index.js', SOURCE, '-target', 'es6',
                       '-main', 'probe/Main', '-o', output]
            result = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10),
                             '17 oak leaf\n')

            wrong = Path(tmp) / 'Wrong.flat'
            wrong.write_text(SOURCE.read_text().replace('super(id, label)', 'super(label, id)'))
            command[2] = wrong
            command[-1] = Path(tmp) / 'wrong.js'
            result = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No overload of 'Entry'", result.stdout + result.stderr)
            self.assertFalse(command[-1].exists())


if __name__ == '__main__':
    unittest.main()
