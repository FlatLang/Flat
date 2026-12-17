from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class NamedDelegationTest(unittest.TestCase):
    def test_evaluation_order_and_skipped_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'main.js'
            subprocess.run(['node', PACKAGE / 'dist/es6/index.js',
                            PACKAGE / 'test-fixtures/delegation/Main.flat', '-target', 'es6',
                            '-main', 'probe/Main', '-o', out], cwd=tmp, check=True)
            self.assertEqual(subprocess.check_output(['node', out], text=True), '3\n1\n1 5 3\n')

    def test_rejects_invalid_named_targets(self):
        base = (PACKAGE / 'test-fixtures/delegation/Main.flat').read_text()
        for args in ['unknown: 1', 'last: 2', '1, first: 2', 'first: true']:
            with self.subTest(args=args), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(base.replace('last: Main.mark(3), first: Main.mark(1)', args))
                out = Path(tmp) / 'main.js'
                result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                         '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("No overload of 'Main'", result.stderr + result.stdout)
                self.assertFalse(out.exists())

    def test_mixed_constructor_shorthand(self):
        source = '''package probe
class Main {
    public construct(Int key, Int: count, Int: size, Bool: wildcard, Int: greedy) {
        external js { console.log(#{key}, #{count}, #{size}, #{wildcard}, #{greedy}); }
    }
    public construct(Int key, Int: minCount, Int: size, Bool: wildcard, Int: greedy, Int: extra = 0) {
        external js { console.log("wrong overload"); }
    }
    public static main() {
        let count = 2
        let size = 3
        let greedy = 4
        let probe = Main(1, size, count, wildcard: true, greedy)
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(source)
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                     '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', out], text=True), '1 2 3 true 4\n')

    def test_generic_shorthand_requires_a_matching_parameter(self):
        source = '''package probe
class Box<T> {
    public construct(T item, Int other) {
        external js { console.log(#{item}, #{other}); }
    }
}
class Main {
    public static main() {
        let x = 1
        let y = 2
        let box = Box<Int>(item: x, y)
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(source)
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                     '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No overload of 'Box'", result.stderr + result.stdout)
            self.assertFalse(out.exists())

    def test_named_only_constructor_parameters(self):
        base = (PACKAGE / 'test-fixtures/delegation/Main.flat').read_text().replace(
            'Int first, Int middle = 5, Int last = 9', 'Int: first, Int: middle = 5, Int: last = 9')
        for call, expected in [('Main()', '3\n1\n1 5 3\n'), ('Main(first: 7)', '7 5 9\n'),
                               ('Main(7)', None), ('Main(7, middle: 2)', None)]:
            with self.subTest(call=call), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(base.replace('let probe = Main()', 'let probe = ' + call))
                out = Path(tmp) / 'main.js'
                result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                         '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True)
                if expected is None:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("No overload of 'Main'", result.stderr + result.stdout)
                    self.assertFalse(out.exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(subprocess.check_output(['node', out], text=True), expected)
