"""Run both paths of an unbraced return through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SOURCE = '''package probe
class Main {
    public static combine(Int left, Int right) -> Int { return left * 10 + right }
    public static choose(Bool skip) -> Int {
        if (!skip) return Main.combine(4,
            Main.combine(0, 2))
        let fallback = 7
        return fallback
    }
    public static main() {
        let first = Main.choose(false)
        let second = Main.choose(true)
        external js { console.log(#{first}, #{second}); }
    }
}
'''


class InlineReturnTests(unittest.TestCase):
    def test_multiline_call_and_fallthrough(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(SOURCE)
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                     '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42 7\n')


if __name__ == '__main__':
    unittest.main()
