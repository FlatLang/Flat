"""Qualified applied locals must bind the child of the selected owner."""
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Future {
    public static class CompletableFuture<T> {
        public construct(visible T value) {}
    }
    public static create<T>(T value) -> CompletableFuture<T> { return CompletableFuture<T>(value) }
}
class Other {
    public static class CompletableFuture<T> {
        public construct(visible T value) {}
    }
}
class Main {
    public static main() {
        let ready = true
        Future.CompletableFuture<Bool> gate = Future.create<Bool>(ready)
        let result = gate.value
        external js { console.log(#{result}); }
    }
}
'''


class QualifiedLocalTests(unittest.TestCase):
    def compile_gate(self, spelling, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(SOURCE.replace('Future.CompletableFuture<Bool> gate', spelling + ' gate'))
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', COMPILER, src, '-target', 'es6', '-main',
                                     'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                    text=True, timeout=30)
            diagnostics = result.stdout + result.stderr
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, diagnostics)
                self.assertFalse(out.exists())
            else:
                self.assertEqual(result.returncode, 0, diagnostics)
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true\n')

    def test_factory_result(self):
        self.compile_gate('Future.CompletableFuture<Bool>')

    def test_wrong_owner_and_argument(self):
        for spelling in ['Other.CompletableFuture<Bool>', 'Future.CompletableFuture<Int>']:
            with self.subTest(spelling=spelling):
                self.compile_gate(spelling, 'initializer')

    def test_invalid_type(self):
        self.compile_gate('Future.CompletableFuture<>', 'Expected generic type argument')
        self.compile_gate('Future.CompletableFuture<Bool, Int>', 'Generic argument count')
        self.compile_gate('Missing.CompletableFuture<Bool>', 'binding.type-unresolved')


if __name__ == '__main__':
    unittest.main()
