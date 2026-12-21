"""Source text at constructor delegation edges, with declared flat/String."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
STRING = '''package flat
class String { public construct(native String text) { external js { console.log(#{text}); } } }
'''
MAIN = '''package flat
class Exception {
    public construct(visible String? message = "") { external js { console.log('parent'); } }
}
class Failure extends Exception {
    public construct(native String raw) { super(ARG); }
}
class Main { public static main() { Failure("native"); } }
'''


class ParentText(unittest.TestCase):
    def check(self, arg, expected=None, source=MAIN):
        with tempfile.TemporaryDirectory() as tmp:
            main, string = Path(tmp) / 'Main.flat', Path(tmp) / 'String.flat'
            main.write_text(source.replace('ARG', arg))
            string.write_text(STRING)
            for first, second in ((main, string), (string, main)):
                with self.subTest(arg=arg, first=first.name):
                    out = first.with_suffix('.js')
                    result = subprocess.run(['node', CLI, first, second, '-target', 'es6',
                                             '-main', 'flat/Main', '-o', out], cwd=tmp,
                                            capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if expected is not None:
                        self.assertEqual(result.returncode, 0, log[-1000:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True,
                                                                 timeout=10), expected)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    failure = report['terminalFailure']
                    self.assertIn("No overload of 'Exception' accepts the supplied receiver and arguments", failure)
                    if report['records']:
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.call-no-match')
                        self.assertTrue(record['source'].endswith('/Main.flat'))
                        self.assertEqual(record['range']['startLine'], 6)
                    else:
                        self.assertIn('/Main.flat; tokens=', failure)
                        self.assertIn('location=6:12-6:', failure)

    def test_source(self):
        self.check('"published"', 'published\nparent\n')
        self.check('message: true ? "yes" : "no"', 'yes\nparent\n')
        self.check('null', 'parent\n')

    def test_invalid(self):
        for arg in ('raw', 'false', 'message: raw', 'unknown: "bad"', 'true ? raw : "no"'):
            self.check(arg)
        self.check('null', source=MAIN.replace('String? message = ""', 'String message'))
