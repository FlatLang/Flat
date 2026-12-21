"""Applied private storage is accessible only from its declaring class."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
BOX = '''package probe
class Box<T> {
    var T hidden
    public construct(T value) { this.hidden = value }
    public static show<U>(Box<U> box) {
        external js { console.log(#{box.hidden}); }
        let result = box.hidden
        external js { console.log(#{result}); }
    }
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let box = Box<Int>(42)
        Box.show(box)
    }
}
'''


class AppliedPrivacy(unittest.TestCase):
    def check(self, main=MAIN, box=BOX, failure=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ('Main.flat', 'Box.flat')]
            for path, source in zip(files, (main, box)):
                path.write_text(source)
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = (result.stdout + result.stderr)[-1500:]
                if failure:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn(failure, log)
                    self.assertIn('hidden', log)
                else:
                    self.assertEqual(result.returncode, 0, log)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n42\n')

    def test_owner(self):
        self.check()

    def test_non_owner(self):
        for read in ('let n = box.hidden', 'external js { console.log(#{box.hidden}); }'):
            with self.subTest(read=read):
                self.check(MAIN.replace('Box.show(box)', read), failure='binding.inaccessible-field')


if __name__ == '__main__':
    unittest.main()
