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

    def test_qualified_return_owner(self):
        source = '''package probe
class Observer {
    public static class Failure { public construct(visible Int code) {} }
    public static create(Int code) -> Failure { return Failure(code) }
}
class Other {
    public static class Failure { public construct(visible Int code) {} }
}
class Main {
    static read(Int code) -> Observer.Failure { return Observer.create(code) }
    public static main() {
        let failure = read(42)
        let value = failure.code
        external js { console.log(#{value}); }
    }
}
'''
        for result_type in ('Observer.Failure', 'Observer.', 'Other.Failure'):
            with self.subTest(result_type=result_type), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(source.replace('-> Observer.Failure', '-> ' + result_type))
                out = Path(tmp) / 'main.js'
                result = subprocess.run(['node', COMPILER, src, '-target', 'es6', '-main',
                                         'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                        text=True, timeout=30)
                log = result.stdout + result.stderr
                if result_type == 'Observer.Failure':
                    self.assertEqual(result.returncode, 0, log[-900:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('invalid-braced-member' if result_type == 'Observer.' else 'cannot return', log.lower())
                    self.assertFalse(out.exists())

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
