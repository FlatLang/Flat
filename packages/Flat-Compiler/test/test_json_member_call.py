"""Check the Json entrypoints' logging calls with public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
JSON_SOURCE = PACKAGE.parent / 'Json/src/flat/json/JsonDeserializer.flat'


class JsonMemberCallTests(unittest.TestCase):
    def compile_call(self, call, output):
        src = output.with_suffix('.flat')
        src.write_text('''package probe
class Log {
    public debug(String text) { external js { console.log(#{text}); } }
}
class Main {
    public static main() {
        let log = Log();
        ''' + call + '''
    }
}
''')
        return subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                               '-main', 'probe/Main', '-o', output], cwd=output.parent,
                              capture_output=True, text=True, timeout=120)

    def test_parse_start_calls(self):
        source = JSON_SOURCE.read_text()
        for kind in ('Array', 'Object'):
            body = source.split('public parse' + kind + '(String json', 1)[1]
            call = body.splitlines()[1].strip()
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_call(call, output)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10),
                                 f'Parsing {kind.lower()} ...\n')

    def test_invalid_logger_calls_do_not_emit(self):
        for call, diagnostic in [('log.("message")', "Expected member name after '.'"),
                                 ('log.missing("message")', "No overload of 'missing'")]:
            with self.subTest(call=call), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_call(call, output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                if call.startswith('log.('):
                    self.assertIn('"startLine":8,"startColumn":13', result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
