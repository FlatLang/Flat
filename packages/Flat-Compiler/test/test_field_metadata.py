"""Exercise metadata arguments in field initializers through public flatc."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Class {}
class Sink {
    public construct(Class? owner = null, Bool enabled = true) {
        external js { console.log(#{owner} != null, #{enabled}); }
    }
}
class Main {
    static Sink sink = Sink(Main.class)
    public static main() {
        let second = Sink(Main.class, false)
    }
}
'''


class FieldMetadataTests(unittest.TestCase):
    def compile(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, text=True, capture_output=True)

    def test_field_and_method(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True), 'true true\ntrue false\n')

    def test_invalid_metadata(self):
        for arg, diagnostic in [('Missing.class', 'binding.type-unresolved'),
                                ('Main.class, 7', 'type.call-no-match')]:
            with self.subTest(arg=arg), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile(SOURCE.replace('Sink(Main.class)', f'Sink({arg})'), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertIn('"startLine":9', result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
