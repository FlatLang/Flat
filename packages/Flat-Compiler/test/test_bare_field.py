from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class BareFieldTest(unittest.TestCase):
    def test_static_constant_before_typed_method(self):
        source = '''package probe
class Levels {
    static Int BINARY_LEVELS = 7

    parseLevel(Int level) -> Int {
        if (level >= BINARY_LEVELS) return level
        return level + 1
    }
    public run() -> Int => parseLevel(6) + parseLevel(8)
}
class Main {
    public static main() {
        let result = Levels().run()
        external js { console.log(#{result}); }
    }
}
'''
        for gap in ['\n\n', ' ']:
            with self.subTest(gap=gap), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(source.replace('7\n\n', '7' + gap))
                js = Path(tmp) / 'program.js'
                result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-main', 'probe/Main',
                    '-target', 'es6', '-o', js], capture_output=True, text=True, cwd=tmp, timeout=45)
                if gap == ' ':
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Unexpected token 'parseLevel'", result.stdout + result.stderr)
                    self.assertFalse(js.exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(subprocess.check_output(['node', js], text=True, timeout=15), '15\n')

    def test_bare_method_after_field(self):
        source = '''package probe
class Recorder {
    visible var Bool failed
    check(Int value) { failed = value == 7 }
    Int count = 7
    read() -> Int => count
    public run() -> Bool {
        check(read())
        return failed
    }
}
class Main {
    public static main() {
        let failed = Recorder().run()
        external js { console.log(#{failed}); }
    }
}
'''
        for separator in ['\n', ' ']:
            with self.subTest(separator=separator), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(source.replace('failed\n    check', 'failed' + separator + '    check'))
                js = Path(tmp) / 'program.js'
                result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-main', 'probe/Main',
                    '-target', 'es6', '-o', js], capture_output=True, text=True, cwd=tmp, timeout=45)
                if separator == '\n':
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(subprocess.check_output(['node', js], text=True, timeout=15), 'true\n')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('invalid-class-syntax', result.stdout + result.stderr)
                    self.assertFalse(js.exists())

    def test_later_line_required(self):
        text = (PACKAGE / 'test-fixtures/bare-field/Main.flat').read_text()
        for separator in ['\n', ' ']:
            with self.subTest(separator=separator), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(text.replace('= 3\n    Int second', '= 3' + separator + '    Int second'))
                js = Path(tmp) / 'program.js'
                result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-main', 'probe/Main',
                    '-target', 'es6', '-o', js], capture_output=True, text=True, cwd=tmp, timeout=45)
                if separator == '\n':
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(subprocess.check_output(['node', js], text=True, timeout=15), '7\n')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Unexpected token 'Int'", result.stdout + result.stderr)
                    self.assertFalse(js.exists())
