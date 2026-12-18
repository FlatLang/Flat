"""Source-local static imports through the public compiler and generated Node code."""
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TOOLS = '''package lib
class Tools {
    visible static Int OFFSET = 2
    static Int SECRET = 5
    public static add(Int n) -> Int { return n + OFFSET; }
    private static add(Bool n) -> Int { return 99; }
    public instance() -> Int { return 1; }
}
'''
OTHER = '''package alt
class Other {
    visible static Int OFFSET = 4
    public static add(Int n) -> Int { return n; }
}
'''


class StaticImportTests(unittest.TestCase):
    def check(self, expression, imports='import static lib/Tools', error=None, expected='42',
              extra='', reverse=False):
        with tempfile.TemporaryDirectory() as tmp:
            main = f'''package app
{imports}
class Main {{
    {extra}
    public static main() {{
        let answer = {expression}
        external js {{ console.log(#{{answer}}); }}
    }}
}}
'''
            files = []
            for name, text in [('Main', main), ('Other', OTHER), ('Tools', TOOLS)]:
                src = Path(tmp) / (name + '.flat')
                src.write_text(text)
                files.append(src)
            if reverse:
                files.reverse()
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', COMPILER, *files, '-threads', '3' if reverse else '1',
                                     '-target', 'es6', '-main', 'app/Main', '-o', out], cwd=tmp,
                                    capture_output=True, text=True, timeout=120)
            log = result.stdout + result.stderr
            if error:
                self.assertNotEqual(result.returncode, 0, log)
                self.assertIn(error, log)
                self.assertFalse(out.exists())
            else:
                self.assertEqual(result.returncode, 0, log)
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected + '\n')

    def test_order_and_repeated_owner(self):
        for reverse in (False, True):
            self.check('add(38) + OFFSET', 'import static lib/Tools\nimport static lib/Tools', reverse=reverse)

    def test_lexical_precedence(self):
        self.check('add(40)', extra='public static add(Int n) -> Int { return n; }', expected='40')

    def test_collisions(self):
        for reverse in (False, True):
            imports = ['import static lib/Tools', 'import static alt/Other']
            if reverse:
                imports.reverse()
            for value in ('OFFSET', 'add(1)'):
                with self.subTest(value=value, reverse=reverse):
                    self.check(value, '\n'.join(imports), 'binding.import-ambiguous', reverse=reverse)

    def test_non_exports(self):
        for value in ('SECRET', 'instance()', 'add(true)'):
            with self.subTest(value=value):
                self.check(value, error='No overload' if value == 'add(true)' else 'binding.import-inaccessible')
        self.check('1', 'import static lib', 'binding.import-unresolved')
        self.check('1', 'import static lib/Missing', 'binding.import-unresolved')
