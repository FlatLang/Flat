"""Public compiler coverage for lexical external type identities."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Main {
    public static class Host {
        external type Handle
        private static var Handle saved
        visible static Handle current {
            get {
                external js { #{saved} = { answer: 42 }; }
                return saved
            }
        }
    }
    public static main() {
        let handle = Host.current
        external js { console.log(#{handle}.answer); }
    }
}
'''


class ExternalTypeTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, text=True, capture_output=True)

    def test_nested_handle(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True), '42\n')

    def test_rejected_handles(self):
        for source, diagnostic in [
            (SOURCE.replace('external type Handle', 'external int Handle'), 'binding.type-unresolved'),
            (SOURCE.replace('public static main', 'static Handle leaked\n    public static main'), 'binding.type-unresolved'),
            (SOURCE.replace('external type Handle', 'external type Handle\n        external type Handle'), 'binding.import-ambiguous'),
            (SOURCE.replace('return saved', 'return 7'), 'cannot return'),
        ]:
            with self.subTest(diagnostic=diagnostic), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(source, output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
