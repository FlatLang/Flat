"""Compile eager trait storage through the public CLI and execute the artifact."""
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'


class TraitStaticField(unittest.TestCase):
    def compile_probe(self, declaration, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'Main.flat'
            output = Path(tmp) / 'main.js'
            source.write_text('package probe\n' + declaration)
            result = subprocess.run(['node', COMPILER, source, '-target', 'es6', '-main',
                                     'probe/Main', '-o', output], cwd=tmp, capture_output=True,
                                    text=True, timeout=90)
            log = result.stdout + result.stderr
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, log)
                self.assertFalse(output.exists())
                return
            self.assertEqual(result.returncode, 0, log[-1200:])
            return subprocess.check_output(['node', output], cwd=tmp, text=True, timeout=15)

    def test_one_eager_instance_across_implementations(self):
        self.assertEqual(self.compile_probe('''trait OutputStream {
    visible static EmptyOutputStream EMPTY = EmptyOutputStream()
}
class EmptyOutputStream implements OutputStream {
    construct() { external js { console.log('init'); } }
    public static read() -> EmptyOutputStream { return OutputStream.EMPTY; }
}
class Other implements OutputStream {
    public static read() -> EmptyOutputStream { return OutputStream.EMPTY; }
}
class Main {
    public static main() {
        external js { console.log('main'); }
        let a = EmptyOutputStream.read(); let b = Other.read();
        external js { console.log(#{a} === #{b} && #{a} != null); }
    }
}'''), 'init\nmain\ntrue\n')

    def test_invalid_storage_does_not_emit(self):
        for field, error in [('Int n', "Expected '='"), ('Int n = ;', 'invalid-non-braced-member'),
                             ('Int n = 1; visible static Int n = 2', 'Duplicate static field'),
                             ('Int n = false', 'Invalid trait field initializer')]:
            with self.subTest(field=field):
                self.compile_probe('trait T { visible static ' + field + ' }\nclass Main { public static main() {} }', error)
