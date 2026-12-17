"""Run lambda reference through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SOURCE = '''package probe
class Main {
    static increment(Int n) -> Int { return n + 1 }
    public static main() {
        let lambda = 41
        let result = increment(lambda)
        external js { console.log(#{result}); }
    }
}
'''


class LambdaReferenceTests(unittest.TestCase):
    def test_lambda_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(SOURCE)
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                     '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n')


if __name__ == '__main__':
    unittest.main()
