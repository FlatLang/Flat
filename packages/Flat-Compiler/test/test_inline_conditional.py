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
    def test_same_line_return_after_inline_write(self):
        source = '''package probe
class Slot {
    visible var Bool hoisted = false
}
class Main {
    static declare(Slot previous, Bool hoisted) {
        if (previous) { if (hoisted) previous.hoisted = true; return }
        external js { console.log('unexpected'); }
    }
    public static main() {
        let slot = Slot()
        declare(slot, false)
        let before = slot.hoisted
        declare(slot, true)
        let after = slot.hoisted
        external js { console.log(#{before}, #{after}); }
    }
}
'''
        for write in ('previous.hoisted = true', 'previous.hoisted =', ''):
            with self.subTest(write=write), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(source.replace('previous.hoisted = true', write))
                out = Path(tmp) / 'main.js'
                result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                         '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                        text=True, timeout=30)
                log = result.stdout + result.stderr
                if write.endswith('true'):
                    self.assertEqual(result.returncode, 0, log[-950:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'false true\n')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('"startLine":7', log)
                    self.assertFalse(out.exists())

    def test_bare_return_in_value_method_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(SOURCE.replace('result = published\n            ? 11 : 22', 'return;'))
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                     '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                    text=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('requires a return value', result.stdout + result.stderr)
            self.assertFalse(out.exists())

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
