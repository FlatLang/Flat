"""Verify branch-local initialization through public flatc and generated Node code."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Main {
    static mark(Int n) -> Int {
        external js { globalThis.trace += #{n}; }
        return n
    }
    static pick(Int mode) -> Int {
        let result = if (mark(mode) == 1) {
            let start = mark(2) + 1
            let end = mark(start + 1)
            mark(end + 1)
        } else {
            let start = mark(6)
            start
        }
        let start = mark(7)
        return result + start
    }
    public static main() {
        external js { globalThis.trace = ''; }
        let a = pick(1)
        let b = pick(0)
        external js { console.log(#{a}, #{b}, globalThis.trace); }
    }
}
'''


class ArmLocalTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, text=True, capture_output=True, timeout=120)

    def test_only_selected_locals_run_once_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10),
                             '12 13 12457067\n')

    def test_invalid_arms_do_not_emit(self):
        for before, after, message in [
            ('mark(end + 1)', '', 'invalid-expression-syntax'),
            ('mark(6)', 'mark(end)', 'Unknown local'),
            ('result + start', 'result + end', 'Unknown local'),
            ('let end', 'let start', 'Duplicate local'),
            ('mark(end + 1)', 'return end', 'invalid-expression-syntax'),
            ('let end', 'let Bool end', 'Local initializer type mismatch'),
        ]:
            with self.subTest(after=after), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(SOURCE.replace(before, after), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
