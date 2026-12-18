"""Check data_ignore storage and the implicit constructor through public flatc."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
data class State {
    visible Int id
    public data_ignore var Int lastMatch
    public data_ignore var Int context
}
class Main {
    public static main() {
        let state = State(5)
        state.lastMatch = 7
        state.context = state.id + state.lastMatch
        let result = state.context
        external js { console.log(#{result}); }
    }
}
'''


class DataIgnoreTest(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=60)

    def test_ignored_fields_remain_writable(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '12\n')

    def test_hidden_storage_cannot_be_read_or_written(self):
        for modifier in ['private ', 'protected ', '']:
            for access in ['let result = state.context', 'state.context = 8']:
                with self.subTest(modifier=modifier, access=access), tempfile.TemporaryDirectory() as tmp:
                    source = SOURCE.replace('public data_ignore var Int context',
                                            modifier + 'data_ignore var Int context')
                    source = source.split('        state.context =')[0] + '        ' + access + '\n    }\n}\n'
                    output = Path(tmp) / 'Main.js'
                    result = self.compile_source(source, output)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Field 'context' is not visible", result.stdout + result.stderr)
                    self.assertFalse(output.exists())

    def test_invalid_fields_do_not_emit(self):
        for source, diagnostic in [
            (SOURCE.replace('data_ignore var', 'data_ignore data_ignore var'), 'Duplicate data_ignore'),
            (SOURCE.replace('var Int context', 'var Int context => 1'), 'requires a stored field'),
            (SOURCE.replace('State(5)', 'State(5, 7, 12)'), "No overload of 'State'"),
        ]:
            with self.subTest(diagnostic=diagnostic), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(source, output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())
