"""Explicit static factory calls in field initializers, in both source orders."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
FACTORY = '''package probe
class Factory {
    public static create<T>() => Box<T>()
    public static class Box<T> { public construct() {} }
}
'''
MAIN = '''package probe
class Main {
    visible Factory.Box<Main> completion = Factory.create<Main>()
    public static main() {
        let first = Main().completion
        let second = Main().completion
        external js { console.log(!!#{first}, #{first} !== #{second}); }
    }
}
'''


class FactoryField(unittest.TestCase):
    def check(self, source, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            main, factory = Path(tmp) / 'Main.flat', Path(tmp) / 'Factory.flat'
            main.write_text(source)
            factory.write_text(FACTORY)
            for first, second in [(main, factory), (factory, main)]:
                with self.subTest(first=first.name, error=error):
                    out = first.with_suffix('.js')
                    result = subprocess.run(['node', CLI, first, second, '-target', 'es6',
                                             '-main', 'probe/Main', '-o', out], cwd=tmp,
                                            capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(error, log[-1600:])
                        self.assertFalse(out.exists())
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True,
                                         timeout=10), 'true true\n')

    def test_nested_result(self):
        self.check(MAIN)

    def test_rejects_invalid_applications(self):
        self.check(MAIN.replace('create<Main>', 'create<Bool>'), 'type.primitive-conversion')
        self.check(MAIN.replace('create<Main>', 'create<Main, Bool>'), 'arity mismatch')
        self.check(MAIN.replace('create<Main>', 'create<Missing>'), 'binding.type-unresolved')
        self.check(MAIN.replace('create<Main>()', 'create<Main>(true)'), 'overload')
