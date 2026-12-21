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
    public construct(private var String name) {}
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

    def test_implicit_write(self):
        stream = '''package flat
trait OutputStream {}
class ConsoleOutputStream implements OutputStream {
    public construct(String message) { write(ARG).write(message) }
    public write(String text) => this { external js { console.log(#{text.data}); } }
}
'''
        self.check('"log"', stream_source=stream.replace('ARG', '"space"'),
                   expected='log\nspace\nspace\nlog\ntrue\n')
        for invalid in ('false', 'null', 'message.data'):
            self.check('"log"', "No overload of 'write'", stream.replace('ARG', invalid))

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

    def test_field_backing(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ('Main.flat', 'String.flat', 'StringCharArray.flat')]
            source0 = '''package flat
class Main {
    public construct(private var String name) {}
    public write() { name = "next"; external { console.log(#{name.chars.data}); } }
    public static main() { let stream = Main("log"); stream.write() }
}
'''
            source1 = '''package flat
import flat/datastruct/list/StringCharArray
class String {
    visible StringCharArray chars
    public construct(native String text) { chars = StringCharArray(text) }
}
'''
            source2 = '''package flat/datastruct/list
class StringCharArray {
    visible native_array native Char[] data
    public construct(native String text) { external { #{data} = #{text}; } }
}
'''
            files[1].write_text(source1)
            for path, storage in [('chars', 'visible'), ('wrong', 'visible'), ('chars', 'private')]:
                files[0].write_text(source0.replace('name.chars', 'name.' + path))
                files[2].write_text(source2.replace('visible', storage))
                for i, inputs in enumerate((files, files[::-1])):
                    out = Path(tmp) / f'{path}-{storage}-{i}.js'
                    result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = (result.stdout + result.stderr)[-1000:]
                    if path == 'chars' and storage == 'visible':
                        self.assertEqual(result.returncode, 0, log)
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'next\n')
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn('Unsupported interpolation path', log)
                        self.assertFalse(out.exists())
