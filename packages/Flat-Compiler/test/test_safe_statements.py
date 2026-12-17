"""Compile consecutive safe calls and execute their effects under Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Scanner {
    public construct(visible Int id) {}
    public cancel() {
        let marker = id
        external js { console.log(#{marker}); }
    }
}
class Main {
    static stop(Scanner? frontMatter, Scanner? topLevelTypes) {
        frontMatter?.cancel()
        topLevelTypes?.cancel()
        external js { console.log('done'); }
    }
    public static main() {
        stop(Scanner(1), Scanner(2))
        stop(null, Scanner(3))
        stop(Scanner(4), null)
        stop(null, null)
    }
}
'''


class SafeStatementTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=60)

    def test_independent_receivers_execute_once_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            run = subprocess.check_output(['node', output], cwd=tmp, text=True, timeout=10)
            self.assertEqual(run.splitlines(), ['1', '2', 'done', '3', 'done', '4', 'done', 'done'])

    def test_safe_effect_cannot_initialize_a_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            source = SOURCE.replace('topLevelTypes?.cancel()', 'let result = topLevelTypes?.cancel()')
            result = self.compile_source(source, output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Safe unit call must be a statement', result.stdout + result.stderr)
            self.assertFalse(output.exists())

    def test_invalid_second_call_does_not_emit(self):
        for tail, diagnostic in [('cancel', "Unexpected token 'topLevelTypes'"),
                                 ('missing()', "No overload of 'missing'"),
                                 ('cancel(1)', "No overload of 'cancel'")]:
            with self.subTest(tail=tail), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                source = SOURCE.replace('topLevelTypes?.cancel()', 'topLevelTypes?.' + tail)
                result = self.compile_source(source, output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
