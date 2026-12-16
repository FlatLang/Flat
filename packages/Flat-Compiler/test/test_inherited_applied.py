"""Resolve the inherited method on its substituted declaring receiver."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class AppliedInheritanceTests(unittest.TestCase):
    def test_nested_parent_contract(self):
        source = PACKAGE / 'test-fixtures/inherited-applied/Main.flat'
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'main.js'
            command = ['node', PACKAGE / 'dist/es6/index.js', source, '-target', 'es6',
                       '-main', 'probe/Main', '-o', output]
            subprocess.run(command, cwd=tmp, check=True, timeout=30, capture_output=True)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '17\n')
            invalid = Path(tmp) / 'Wrong.flat'
            invalid.write_text(source.read_text().replace('child.marker(true,17)', 'child.marker(17,true)'))
            command[2] = invalid
            command[-1] = Path(tmp) / 'wrong.js'
            result = subprocess.run(command, cwd=tmp, timeout=30, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No overload of 'marker'", result.stdout + result.stderr)
            self.assertFalse(command[-1].exists())


if __name__ == '__main__':
    unittest.main()
