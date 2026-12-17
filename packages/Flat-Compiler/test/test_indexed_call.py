"""Run indexed call through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SOURCE = '''package probe
class Bucket {
    public addAll(Int value) { external js { console.log(#{value}); } }
}
class Main {
    static index() -> Int { external js { console.log('index'); } return 0 }
    public static main() {
        let incoming = [Bucket()]
        incoming[index()].addAll(42)
        external js { console.log('done'); }
    }
}
'''


class IndexedCallTests(unittest.TestCase):
    def test_indexed_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(SOURCE)
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                     '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'index\n42\ndone\n')


if __name__ == '__main__':
    unittest.main()
