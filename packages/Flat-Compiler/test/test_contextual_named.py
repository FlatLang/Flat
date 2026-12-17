"""Exercise a local named `named` through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SOURCE = '''package probe
class Counter {
    public construct(visible Int base) {}
    public add(Int amount) -> Int { return base + amount }
}
class Main {
    public static main() {
        let named = Counter(40)
        let result = named.add(amount: 2)
        external js { console.log(#{result}); }
    }
}
'''


class ContextualNamedTests(unittest.TestCase):
    def test_receiver_and_argument_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(SOURCE)
            out = Path(tmp) / 'main.js'
            command = ['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                       '-main', 'probe/Main', '-o', out]
            result = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n')

            src.write_text(SOURCE.replace('amount: 2', 'amount: true'))
            command[-1] = Path(tmp) / 'invalid.js'
            result = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No overload of 'add'", result.stdout + result.stderr)
            self.assertFalse(command[-1].exists())


if __name__ == '__main__':
    unittest.main()
