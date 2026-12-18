"""Compile nested interpolations through public flatc and execute both branches."""
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Main {
    public static format(Bool flag, Int value) -> String {
        return "prefix #{flag ? "inner #{value}" : ""} suffix"
    }
    public static main() {
        let first = Main.format(true, 7)
        let second = Main.format(false, 8)
        external js { console.log(#{first}); console.log(#{second}); }
    }
}
'''


class NestedInterpolation(unittest.TestCase):
    def test_quoted_operands_inside_nested_holes(self):
        nested = '''"outer #{flag ? "middle #{flag ? "'#{value}'" : "}"}" : "off"} end"'''
        source = SOURCE.replace('"prefix #{flag ? "inner #{value}" : ""} suffix"', nested)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            out = Path(tmp) / 'main.js'
            src.write_text(source)
            result = subprocess.run(['node', COMPILER, src, '-target', 'es6', '-main',
                                     'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1100:])
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                             "outer middle '7' end\nouter off end\n")

    def test_nested_string_before_following_method(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            out = Path(tmp) / 'main.js'
            for text in (SOURCE, SOURCE.replace('inner #{value}', 'inner #{missing}'),
                         SOURCE.replace('} suffix', ' suffix')):
                with self.subTest(source=text):
                    src.write_text(text)
                    result = subprocess.run(['node', COMPILER, src, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                            text=True, timeout=30)
                    log = result.stdout + result.stderr
                    if text == SOURCE:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         'prefix inner 7 suffix\nprefix  suffix\n')
                        out.unlink()
                    else:
                        self.assertNotEqual(result.returncode, 0, log[-900:])
                        self.assertFalse(out.exists())
