"""Run the typed local statement boundary fixture through the built public compiler."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class TypedLocalBoundaryTests(unittest.TestCase):
    def test_typed_locals_bind_and_evaluate_in_order(self):
        self.check_output('Main.flat', '-1,4,1')

    def test_member_write_then_array_local(self):
        self.check_output('Arrays.flat', 'true\ntrue true')

    def check_output(self, fixture, expected):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'main.js'
            subprocess.run(['node', PACKAGE / 'dist/es6/index.js',
                            PACKAGE / 'test-fixtures/typed-local-boundary' / fixture, '-target', 'es6',
                            '-main', 'probe/Main', '-o', output], cwd=tmp, check=True, timeout=30,
                           stdout=subprocess.PIPE)
            result = subprocess.run(['node', output], cwd=tmp, check=True, timeout=10,
                                    capture_output=True, text=True)
            self.assertEqual(result.stdout.strip(), expected)


if __name__ == '__main__':
    unittest.main()
