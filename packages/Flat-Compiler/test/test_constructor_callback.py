"""Run default and supplied constructor callbacks through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SOURCE = '''package probe
class Probe {
    visible Bool stopped
    public construct(visible Int limit, cancelled() -> Bool = { false }) {
        this.stopped = cancelled()
    }
}
class Main {
    public static main() {
        let first = Probe(1)
        let second = Probe(2, { true })
        let a = first.stopped
        let b = second.stopped
        let n = second.limit
        external js { console.log(#{a}, #{b}, #{n}); }
    }
}
'''


class ConstructorCallbackTests(unittest.TestCase):
    def test_default_and_supplied_callback(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(SOURCE)
            out = Path(tmp) / 'main.js'
            command = ['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                       '-main', 'probe/Main', '-o', out]
            result = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'false true 2\n')

            src.write_text(SOURCE.replace('{ true }', '{ 7 }'))
            command[-1] = Path(tmp) / 'wrong.js'
            result = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No overload of 'Probe'", result.stdout + result.stderr)
            self.assertFalse(command[-1].exists())


if __name__ == '__main__':
    unittest.main()
