"""Exercise receiver identity across a target child through the public driver."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
FIXTURE = PACKAGE / 'test-fixtures/receiver-forward'
COMPILER = Path(os.environ.get('FLATC_SCRIPT', PACKAGE / 'dist/es6/index.js')).resolve()


class ReceiverForwardTests(unittest.TestCase):
    def check_program(self, original='', replacement='', diagnostic=None):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            source = (FIXTURE / 'Main.flat').read_text()
            if original:
                self.assertEqual(source.count(original), 1)
                source = source.replace(original, replacement)
            main.write_text(source)
            owner = FIXTURE / 'Writer.flat'
            child = FIXTURE / 'Writer.js.flat'
            for i, inputs in enumerate(((owner, child, main), (main, child, owner))):
                output = Path(tmp) / f'main{i}.js'
                result = subprocess.run(['node', COMPILER, *inputs, '-target', 'es6',
                                         '-main', 'probe/Main', '-o', output], cwd=tmp,
                                        capture_output=True, text=True, timeout=30)
                if diagnostic:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(diagnostic, result.stderr + result.stdout)
                    self.assertFalse(output.exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    run = subprocess.run(['node', output], cwd=tmp, check=True,
                                         capture_output=True, text=True, timeout=10)
                    self.assertEqual(run.stdout, '7\n8\ntrue true\n')

    def test_receiver_identity_in_both_source_orders(self):
        self.check_program()

    def test_rejects_wrong_argument_and_unrelated_result(self):
        self.check_program('line(7)', 'line(false)', 'line')
        self.check_program('let Writer result', 'let Main result', 'binding.local-initializer-type')


if __name__ == '__main__':
    unittest.main()
