"""Check scheduling and async callback contracts through the public compiler."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
FIXTURE = PACKAGE / 'test-fixtures/async-block/Main.flat'


class AsyncBlockTests(unittest.TestCase):
    def compile_fixture(self, source, output):
        return subprocess.run(['node', PACKAGE / 'dist/es6/index.js', source, '-target', 'es6',
                               '-main', 'probe/Main', '-o', output], cwd=output.parent,
                              timeout=30, capture_output=True, text=True)

    def test_deferred_invocation_capture_and_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'main.js'
            result = self.compile_fixture(FIXTURE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            run = subprocess.run(['node', '--unhandled-rejections=strict', output], cwd=tmp,
                                 timeout=10, check=True, capture_output=True, text=True)
            self.assertEqual(run.stdout.splitlines(), ['scheduled', 'body', 'tick', 'resolved',
                                                       'scheduled', 'tick', 'caught'])

    def test_sync_parameter_rejects_explicit_async_without_emission(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'Main.flat'
            source.write_text(FIXTURE.read_text().replace('async action()', 'action()'))
            output = Path(tmp) / 'main.js'
            result = self.compile_fixture(source, output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No overload of 'from'", result.stdout + result.stderr)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
