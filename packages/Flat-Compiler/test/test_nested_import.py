"""Resolve a dotted import against its actual enclosing declaration."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
LIB = '''package lib
class Outer {
    class Child { public static answer() -> Int => 42 }
    public static class Second { public static value() -> Int => 7 }
}
'''
MAIN = '''package app
import lib/Outer.Child
import lib/Outer.Second
class Main {
    public static main() {
        let a = Child.answer()
        let b = Second.value()
        external js { console.log(#{a}, #{b}); }
    }
}
'''


class NestedImportTests(unittest.TestCase):
    def check(self, main=MAIN, library=LIB, error=None, child=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, text in [('Main', main), ('Outer', library),
                               ('Other', LIB.replace('package lib', 'package other').replace('42', '99')),
                               ('Child', child or 'package missing/Outer\nclass Child { public static answer() -> Int => 13 }')]:
                src = Path(tmp) / (name + '.flat')
                src.write_text(text)
                files.append(src)
            for threads in ('1', '3'):
                out = Path(tmp) / (threads + '.js')
                result = subprocess.run(['node', CLI, *files, '-threads', threads, '-target', 'es6',
                                         '-main', 'app/Main', '-o', out], cwd=tmp, capture_output=True,
                                        text=True, timeout=90)
                log = result.stdout + result.stderr
                if error:
                    self.assertNotEqual(result.returncode, 0, log)
                    self.assertIn(error, log)
                    if error.startswith('binding.import-'):
                        self.assertIn('Main.flat:2:1', log)
                    self.assertFalse(out.exists())
                else:
                    self.assertEqual(result.returncode, 0, log)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42 7\n')
                files.reverse()

    def test_file_companion_and_namespace_root(self):
        library = '''package lib
class Outer { public static local() -> Int => Child.answer() }
class Child { public static answer() -> Int => 42 }
'''
        main = MAIN.replace('import lib/Outer.Child\nimport lib/Outer.Second', 'import lib')
        main = main.replace('Child.answer()', 'Outer.local()').replace('Second.value()', 'Child.answer()')
        root = 'package lib\nclass Child { public static answer() -> Int => 7 }'
        self.check(main, library, child=root)
        self.check(main.replace('import lib', 'import lib/Outer\nimport lib/Child'), library, child=root)
        self.check(main.replace('import lib', 'import lib/Outer.Child\nimport lib/Child'), library,
                   'binding.import-ambiguous', child=root)
        self.check(main.replace('import lib', 'import lib/Child'), library, 'binding.import-unresolved')

    def test_entrypoint_counts_file_companions_but_not_nested_classes(self):
        main = 'class Main { public static main() { external js { console.log(42); } } }'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            host = root / 'Host.flat'
            host.write_text('package app\nclass Host {}\n' + main)
            other = root / 'Other.flat'
            other.write_text('package app\nclass Other {}\n' + main)
            nested = root / 'Nested.flat'
            nested.write_text('package app\nclass Nested { ' + main + ' }')
            standalone = root / 'Main.flat'
            standalone.write_text('package app\n' + main)
            for case, (files, target, success) in enumerate([
                ([host, nested], 'app/Main', True),
                ([host, other], 'app/Host/Main', True),
                ([nested], 'app/Main', False),
                ([host, other], 'app/Main', False),
                ([host, standalone], 'app/Main', False),
            ]):
                for threads in ('1', '3'):
                    out = root / f'{case}-{threads}.js'
                    result = subprocess.run(['node', CLI, *files, '-threads', threads, '-target', 'es6',
                                             '-main', target, '-o', out], cwd=root,
                                            capture_output=True, text=True, timeout=90)
                    log = result.stdout + result.stderr
                    if success:
                        self.assertEqual(result.returncode, 0, log)
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n')
                    else:
                        self.assertNotEqual(result.returncode, 0, log)
                        self.assertIn("'app/Main' must resolve to exactly one declaration", log)
                        self.assertFalse(out.exists())
                    files.reverse()

    def test_exact_nested_identity(self):
        self.check()

    def test_fucli_exception_names(self):
        library = LIB.replace('package lib', 'package flat/fucli').replace('Outer', 'FuCli')
        main = MAIN.replace('lib/Outer', 'flat/fucli/FuCli')
        for short, name in [('Child', 'InvalidCliArgumentException'), ('Second', 'RequiredCliArgumentException')]:
            library = library.replace(short, name)
            main = main.replace(short, name)
        self.check(main, library.replace('public static class', 'class'))

    def test_wrong_namespace(self):
        self.check(main=MAIN.replace('lib/Outer.Child', 'missing/Outer.Child'), error='binding.import-unresolved')

    def test_private(self):
        self.check(library=LIB.replace('class Child', 'private class Child'), error='binding.import-private')

    def test_private_ancestor(self):
        self.check(main=MAIN.replace('Outer.Child', 'Outer.Hidden.Child'),
                   library=LIB.replace('class Child', 'private class Hidden { class Child').replace(
                       'public static class Second', '} public static class Second'), error='binding.import-private')

    def test_duplicate_child(self):
        self.check(library=LIB.replace('class Child', 'class Child {} class Child'), error='Duplicate nested type')

    def test_conflicting_imports(self):
        self.check(main=MAIN.replace('class Main', 'import other/Outer.Child\nclass Main'),
                   error='binding.import-ambiguous')
