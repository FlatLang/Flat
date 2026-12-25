"""Constructor stages are not virtual methods, even when the spellings coincide."""
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_structured_returns

BASE = '''package probe
class Base { public construct() {} }
'''
MAIN = '''package probe
class Child extends Base {
    public constructorBody() -> Int => 42
}
class Main {
    public static main() {
        let value = Child().constructorBody()
        external js { console.log(#{value}); }
    }
}
'''


class ConstructorIdentity(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check

    def test_source_methods(self):
        for name in ('constructorBody', 'constructorFields'):
            self.check(MAIN.replace('constructorBody', name), dict(Base=BASE), '42\n')

    def test_real_override(self):
        base = BASE.replace('construct() {}', 'construct() {} public constructorBody() -> Int => 1')
        source = MAIN.replace('public constructorBody', 'override public constructorBody').replace(
            'let value = Child().constructorBody()', 'Base item = Child()\n        let value = item.constructorBody()')
        self.check(source, dict(Base=base), '42\n')

    def test_invalid_contracts(self):
        for method, error in [('public constructorBody() -> Bool => true', "Invalid override 'constructorBody'"),
                              ('public abstract constructorBody() -> Int', "must implement abstract method 'constructorBody'")]:
            base = BASE.replace('class Base', 'abstract class Base').replace('construct() {}', 'construct() {} ' + method)
            source = MAIN if 'Bool' in method else MAIN.replace('constructorBody', 'other')
            with tempfile.TemporaryDirectory() as tmp:
                files = [Path(tmp, name) for name in ('Base.flat', 'Main.flat')]
                files[0].write_text(base)
                files[1].write_text(source)
                for order in (files, files[::-1]):
                    with self.subTest(method=method, first=order[0].name):
                        out = Path(tmp, 'out.js')
                        result = subprocess.run(['node', test_structured_returns.CLI, *order, '-target', 'es6',
                                                 '-main', 'probe/Main', '-o', out], cwd=tmp,
                                                capture_output=True, text=True, timeout=60)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(error, result.stdout + result.stderr)
                        self.assertFalse(out.exists())
