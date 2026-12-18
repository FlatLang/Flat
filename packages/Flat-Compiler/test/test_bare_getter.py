"""Exercise neighboring arrow getters through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class GroupTokenPattern {
    public construct(visible Int code) {}
}
class Patterns {
    visible GroupTokenPattern pattern => GroupTokenPattern(testClassesPattern.code + 1)
    GroupTokenPattern testClassesPattern => GroupTokenPattern(6)
}
class Main {
    public static main() {
        let patterns = Patterns()
        let result = patterns.pattern.code
        external js { console.log(#{result}); }
    }
}
'''


NESTED = '''package probe
class Box<T> { public construct(visible T value) {} }
class Pair<A, B> { public construct(visible B value) {} }
class Main {
    static make() -> Pair<Box<Int>, Int> { return Pair<Box<Int>, Int>(42) }
    Pair<Box<Int>, Int> stored = make()
    Pair<Box<Int>, Int> first => stored
    Pair<Box<Int>, Int> second => first
    public static main() {
        let owner = Main()
        let result = owner.second.value
        external js { console.log(#{result}); }
    }
}
'''


class BareGetterTest(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=60)

    def test_later_getter_is_read_by_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '7\n')

    def test_applied_getters_after_initialized_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(NESTED, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '42\n')

    def test_invalid_getter_does_not_emit(self):
        for source, diagnostic in [
            (NESTED.replace('second => first', 'second => 42'), "Method 'second' cannot return"),
            (NESTED.replace('second => first', 'second =>'), 'Expected property body'),
            (NESTED.replace('stored\n    Pair', 'stored Pair'), "Unexpected token 'Pair'"),
            (SOURCE.replace('1)\n    Group', '1) Group'), "Unexpected token 'GroupTokenPattern'"),
            (SOURCE.replace('=> GroupTokenPattern(6)', '=>'), 'Expected property body'),
        ]:
            with self.subTest(diagnostic=diagnostic), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(source, output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())
