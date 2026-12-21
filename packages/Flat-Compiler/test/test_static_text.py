"""Static imports adapt source text, never arbitrary native values."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TOOLS = '''package flat
class Tools {
    public static format(String text, Bool flag = false) -> String => text
}
'''
STRING = '''package flat
class String {
    visible native String data
    public construct(native String text) { data = text }
}
'''
MAIN = '''package flat
import static flat/Tools
class Main {
    public static run(Int n, native String raw) -> String {
        return format("item:#{n}")
    }
    public static main() {
        let result = run(42, "raw").data
        external js { console.log(#{result}); }
    }
}
'''


class StaticText(unittest.TestCase):
    def check(self, main=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Tools.flat'
            src.write_text(main)
            ext.write_text(TOOLS)
            text = Path(tmp) / 'String.flat'
            text.write_text(STRING)
            for i, order in enumerate(((src, ext, text), (text, ext, src))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'flat/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         'item:42\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], error[0])
                    self.assertIn(error[1], record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error[2])

    def test_interpolation(self):
        self.check()

    def test_invalid_arguments(self):
        for argument in ('raw', 'n'):
            self.check(MAIN.replace('"item:#{n}"', argument),
                       ('type.call-no-match', "'format'", (5, 16, 5, 24 + len(argument))))
