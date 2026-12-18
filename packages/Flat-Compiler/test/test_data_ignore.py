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

    def test_java_oracle_visibility_and_constructor(self):
        source = SOURCE.replace('public data_ignore var Int lastMatch',
                                'private data_ignore var Int hidden = 11\n    data_ignore var Int implicitValue = 22')
        source = source.replace('public data_ignore var Int context', 'public data_ignore var Int shown = 33')
        source = source.split('        state.lastMatch =')[0] + """        let a = state.hidden
        let b = state.implicitValue
        let c = state.shown
        let d = state.id
        external js { console.log(#{a}, #{b}, #{c}, #{d}); }
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(source, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '11 22 33 5\n')

    def test_invalid_fields_do_not_emit(self):
        for source, diagnostic in [
            (SOURCE.replace('public data_ignore var Int context', 'private var Int context'), "Field 'context' is not visible"),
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
