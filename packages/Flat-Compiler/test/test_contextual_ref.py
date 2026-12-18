"""Exercise contextual ref and explicit function references through flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Main {
    static increment(Int value) -> Int { return value + 1 }
    static add(Int first, Int second) -> Int { return first + second }
    static forward(Int ref) -> Int {
        return add(
            ref,
            increment(ref)
        )
    }
    public static main() {
        let ref = 20
        let callback = ref increment
        let result = callback(forward(ref))
        external js { console.log(#{result}); }
    }
}
'''


class ContextualRefTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, text=True, capture_output=True, timeout=120)

    def test_forward_and_invoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '42\n')

    def test_invalid_references_do_not_emit(self):
        for before, after, diagnostic in [
            ('ref increment', 'ref 42', 'invalid-expression-syntax'),
            ('ref increment', 'ref missing', "Function reference 'missing'"),
            ('Int ref', 'Int other', "Unknown local 'ref'"),
        ]:
            with self.subTest(after=after), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(SOURCE.replace(before, after), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
