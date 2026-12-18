"""Exercise explicitly named storage through the public compiler and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Main {
    public static main() {
        external_name native var Object data
        external_name var Object value
        external_name native var Int count
        external {
            data = JSON.parse('{"n":41}');
            count = data.n;
            value = #{data};
        }
        let next = count + 1
        external { console.log(value === data, #{next}); }
    }
}
'''


class ExternalLocalTests(unittest.TestCase):
    def compile_probe(self, source, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'Main.flat'
            path.write_text(source)
            out = path.with_suffix('.js')
            result = subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                    cwd=tmp, capture_output=True, text=True, timeout=60)
            log = result.stdout + result.stderr
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, log)
                self.assertFalse(out.exists())
            else:
                self.assertEqual(result.returncode, 0, log)
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true 42\n')

    def test_raw_writes_and_flat_reads(self):
        self.compile_probe(SOURCE)

    def test_invalid_storage_does_not_emit(self):
        for declaration, error in [
            ('external_name external_name var Int count', 'Duplicate external_name'),
            ('external_name native var Int', 'requires a type and name'),
            ('external_name var Int data', 'Duplicate local'),
            ('external_name var Int count = true', 'Int'),
            ('external_name var Int eval = 0; var Int count', 'strict ES6 binding'),
        ]:
            with self.subTest(declaration=declaration):
                self.compile_probe(SOURCE.replace('external_name native var Int count', declaration), error)


if __name__ == '__main__':
    unittest.main()
