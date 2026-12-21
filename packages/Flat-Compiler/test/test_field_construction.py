"""Field constructors adapt source text before the declared trait upcast."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
CLI = PACKAGE / 'dist/es6/index.js'
MAIN = '''package flat
class Main {
    public static OutputStream out = ConsoleOutputStream("log")
    public static main() { external js { console.log(#{out} != null); } }
}
'''
STREAM = '''package flat
trait OutputStream {}
class ConsoleOutputStream implements OutputStream {
    public construct(private String name) {}
}
'''


class FieldConstruction(unittest.TestCase):
    def check(self, expression, failure=None, stream_source=STREAM, expected="log\ntrue\n"):
        with tempfile.TemporaryDirectory() as tmp:
            main, stream = Path(tmp) / 'Main.flat', Path(tmp) / 'ConsoleOutputStream.flat'
            main.write_text(MAIN.replace('"log"', expression))
            stream.write_text(stream_source)
            files = [main, stream, PACKAGE / 'test-fixtures/generic-index-key/String.flat']
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = (result.stdout + result.stderr)[-1300:]
                if failure:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn(failure, log)
                else:
                    self.assertEqual(result.returncode, 0, log)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)

    def test_object_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            files = [main, PACKAGE / 'test-fixtures/generic-index-key/String.flat']
            for target in ('Object', 'Other'):
                main.write_text('''package flat
class Object {}
class Other {}
class Main {
    public static log(''' + target + ''' obj = "default") { external js { console.log(#{obj} != null); } }
    public static main() { log() }
}
''')
                for i, inputs in enumerate((files, files[::-1])):
                    out = Path(tmp) / f'{target}{i}.js'
                    result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = (result.stdout + result.stderr)[-1000:]
                    if target == 'Object':
                        self.assertEqual(result.returncode, 0, log)
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'default\ntrue\n')
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn('cannot convert', log)
                        self.assertFalse(out.exists())

    def test_declared_string(self):
        self.check('"log"')

    def test_invalid_arguments(self):
        for expression in ('false', 'null', '42'):
            with self.subTest(expression=expression):
                self.check(expression, "No overload of 'ConsoleOutputStream'")

    def test_unrelated_destination(self):
        self.check('"log"', 'cannot convert', STREAM.replace(' implements OutputStream', ''))

    def test_native_constructor_adapter(self):
        self.check('String("log").data', expected='log\nlog\ntrue\n')
