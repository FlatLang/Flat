"""Constructor defaults must allocate declared arrays, not native storage."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package probe
class Main {
    public static main() {
        let a = Signature()
        let b = Signature()
        external js { console.log(#{a} !== #{b}); }
    }
}
'''
SIGNATURE = '''package probe
class Signature {
    public construct(String[] names = String[], native_array Int[] raw = Int[]) {
        let count = names.count
        external js { console.log(#{count}, Array.isArray(#{raw})); }
    }
}
'''


class ArrayDefaultTests(unittest.TestCase):
    def check_default(self, signature, failure=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, source in [('Main', MAIN), ('Signature', signature),
                                 ('String', 'package probe\nclass String { public construct(native String text) {} }'),
                                 ('Array', 'package probe\nclass Array<E> { visible Int count = 42; public construct() {} }')]:
                path = Path(tmp) / f'{name}.flat'
                path.write_text(source)
                files.append(path)
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = result.stdout + result.stderr
                if failure:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn(failure, log)
                    self.assertIn('Signature.flat; tokens=[6,40); location=3:12-6:6;', log)
                else:
                    self.assertEqual(result.returncode, 0, log[-1200:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                     '42 true\n42 true\ntrue\n')

    def test_default_storage(self):
        self.check_default(SIGNATURE)

    def test_incompatible_defaults(self):
        self.check_default(SIGNATURE.replace('names = String[]', 'names = Int[]'), 'cannot convert')
        self.check_default(SIGNATURE.replace('raw = Int[]', 'raw = Bool[]'), 'cannot convert')


if __name__ == '__main__':
    unittest.main()
