"""Run the static lazy array fixture through the built public compiler."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class StaticLazyArrayTests(unittest.TestCase):
    def test_lazy_getters_after_storage(self):
        source = '''package probe
class Box {
    var Int base
    lazy static Int[] items => [1, 42]
    lazy static Int answer => Box.items[1]
    public read() -> Int { return Box.answer }
}
class Main {
    public static main() {
        let result = Box().read()
        external js { console.log(#{result}); }
    }
}
'''
        header = 'lazy static Int[] items => [1, 42]'
        cases = [(header, None), ('lazy ' + header, 'Duplicate lazy modifier'),
                 ('lazy Int[] items => [1, 42]', 'Lazy property requires a synchronous static'),
                 ('lazy static Int[] items =>', 'Expected property body')]
        for replacement, error in cases:
            with self.subTest(header=replacement), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                text = source.replace(header, replacement)
                if error:
                    text = text.replace('    lazy static Int answer => Box.items[1]\n', '')
                    text = text.replace('return Box.answer', 'return 0')
                src.write_text(text)
                output = Path(tmp) / 'main.js'
                result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                         '-main', 'probe/Main', '-o', output], cwd=tmp, capture_output=True,
                                        text=True, timeout=30)
                log = result.stdout + result.stderr
                if not error:
                    self.assertEqual(result.returncode, 0, log[-950:])
                    self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '42\n')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, log)
                    self.assertFalse(output.exists())

    def test_delayed_single_evaluation_and_array_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'main.js'
            subprocess.run(['node', PACKAGE / 'dist/es6/index.js',
                            PACKAGE / 'test-fixtures/static-lazy-array/Main.flat', '-target', 'es6',
                            '-main', 'probe/Main', '-o', output], cwd=tmp, check=True, timeout=30,
                           stdout=subprocess.PIPE)
            result = subprocess.run(['node', output], cwd=tmp, check=True, timeout=10,
                                    capture_output=True, text=True)
            self.assertEqual(result.stdout.strip(), 'once:same:1,2')


if __name__ == '__main__':
    unittest.main()
