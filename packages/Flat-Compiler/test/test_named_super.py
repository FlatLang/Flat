"""Run labeled parent constructor calls through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Parent {
    public construct(visible Int first, visible Int middle = 7, visible Int last = 8) {}
}
class Child extends Parent {
    public construct() => super(last: Main.mark(3),
        first: Main.mark(1))
}
class Main {
    public static mark(Int value) -> Int {
        external js { console.log(#{value}); }
        return value
    }
    public static main() {
        let item = Child()
        let a = item.first
        let b = item.middle
        let c = item.last
        external js { console.log(#{a}, #{b}, #{c}); }
    }
}
'''


class NamedSuperTests(unittest.TestCase):
    def compile_child(self, arguments=None, error=None, source=SOURCE):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            out = Path(tmp) / 'main.js'
            source = source if arguments is None else source.replace(
                'last: Main.mark(3),\n        first: Main.mark(1)', arguments)
            src.write_text(source)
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
                return subprocess.check_output(['node', out], text=True, timeout=10)

    def test_source_order_and_skipped_default(self):
        self.assertEqual(self.compile_child(), '3\n1\n1 7 3\n')

    def test_numeric_labels_and_trailing_default(self):
        self.assertEqual(self.compile_child('first: 64, middle: 256'), '64 256 8\n')

    def test_chained_defaults_and_trailing_parents(self):
        source = '''package probe
class Root {
    public construct(visible Int first, visible Int middle = Main.mark(8), visible Int last = 9) {}
}
class Parent extends Root {
    public construct(Int n) => super(last: Main.mark(3), first: Main.mark(n)) {
        external js { console.log('parent', #{n}); }
    }
}
class Child extends Parent {
    public construct(Int n, Int extra = Main.mark(n + 5)) => super(n + extra) {
        external js { console.log('child', #{n}, #{extra}); }
    }
    public construct(Bool use) => this(n: Main.mark(1))
    public construct() => this(true)
}
''' + 'class Main {' + SOURCE.split('class Main {')[1]
        self.assertEqual(self.compile_child(source=source),
                         '1\n6\nchild 1 6\nparent 7\n3\n7\n8\n7 8 3\n')
        self.compile_child(source=source.replace('Main.mark(8)', 'Main.mark(true)'),
                           error='mark')

    def test_invalid_parent_arguments(self):
        for args in ['bad: 1', 'first: true', 'last: 1', '1, first: 2']:
            with self.subTest(args=args):
                self.compile_child(args, "No overload of 'Parent'")
        self.compile_child('first: 1, first: 2', 'Duplicate named argument')


if __name__ == '__main__':
    unittest.main()
