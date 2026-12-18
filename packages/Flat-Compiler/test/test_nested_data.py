"""Construct a nested data class through public flatc and run its generated fields."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class PackageFileUtil {
    data class JsonLocation {
        visible Int start
        visible Int end
        visible Bool found
    }
    public static locate() -> JsonLocation {
        return JsonLocation(start: 3, end: 8, found: true)
    }
}
class Main {
    public static main() {
        let location = PackageFileUtil.locate()
        let size = location.end - location.start
        let found = location.found
        external js { console.log(#{size}, #{found}); }
    }
}
'''


class NestedDataTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=120)

    def test_named_field_constructor(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '5 true\n')

    def test_invalid_children_do_not_emit(self):
        for before, after, diagnostic in [
            ('data class JsonLocation', 'data class', 'Expected class name'),
            ('public static locate', 'class JsonLocation {} public static locate', 'Duplicate nested type'),
            ('found: true', 'found: 3', 'No overload'),
        ]:
            with self.subTest(after=after), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(SOURCE.replace(before, after), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
