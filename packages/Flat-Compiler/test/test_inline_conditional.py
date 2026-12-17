"""Run inline conditional through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SOURCE = '''package probe
class Main {
    static choose(Bool active, Bool published) -> Int {
        var Int result = 0
        if (active) result = published
            ? 11 : 22
        else result = 33
        return result
    }
    public static main() {
        let a = choose(true, true)
        let b = choose(true, false)
        let c = choose(false, true)
        external js { console.log(#{a}, #{b}, #{c}); }
    }
}
'''


class InlineConditionalTests(unittest.TestCase):
    def test_inline_conditional(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(SOURCE)
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                     '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '11 22 33\n')


if __name__ == '__main__':
    unittest.main()
