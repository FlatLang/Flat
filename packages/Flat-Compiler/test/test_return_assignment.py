"""Execute direct assignment returns through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Cache {
    visible var Int lastMatch = 0
    next(Int value) -> Int {
        external js { process.stdout.write('R'); }
        return value + 1
    }
    public save(Int match) -> Int {
        return lastMatch = next(match)
    }
    public shadow() -> Int {
        var Int lastMatch = 1
        return lastMatch = 9
    }
}
class Main {
    public static main() {
        let cache = Cache()
        let result = cache.save(6)
        let local = cache.shadow()
        let stored = cache.lastMatch
        external js { console.log(#{result}, #{local}, #{stored}); }
    }
}
'''


class ReturnAssignmentTest(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=60)

    def test_one_store_and_local_shadowing(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), 'R7 9 7\n')

    def test_invalid_stores_do_not_emit(self):
        for old, new, diagnostic in [
            ('next(match)', '', 'Expected assignment value'),
            ('next(match)', 'true', 'Field assignment type mismatch'),
            ('visible var', 'visible', 'mutable instance field'),
            ('var Int lastMatch = 1', 'let Int lastMatch = 1', 'mutable local'),
            ('return lastMatch = next', 'return missing = next', "'missing'"),
        ]:
            with self.subTest(new=new), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(SOURCE.replace(old, new), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())
