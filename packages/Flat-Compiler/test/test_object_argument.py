"""Source text constructs canonical storage inside the lazy argument."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SINK = '''package flat
class Object {}
class String extends Object { public construct(native String text) { external js { console.log(#{text}); } } }
class Sink {
    public trace(lazy Object value, Bool: enabled = true) {
        if (enabled) { let result = value }
    }
}
'''
MAIN = '''package flat
class Main {
    public static run(Sink sink, Int n) {
        sink.trace("n=#{n}")
        sink.trace("skipped=#{n}", enabled: false)
    }
    public static main() { run(Sink(), 42) }
}
'''


class ObjectArgument(unittest.TestCase):
    def check(self, main=MAIN, sink=SINK, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Sink.flat'
            src.write_text(main)
            ext.write_text(sink)
            for i, order in enumerate(((src, ext), (ext, src))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'flat/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         'n=42\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    self.assertEqual(report['diagnosticCount'], 1)
                    self.assertTrue(report['cleanupSettled'])
                    self.assertFalse(report['cancelled'])
                    record, = report['records']
                    self.assertEqual(record['code'], error)
                    self.assertEqual(Path(record['source']).resolve(), src.resolve())
                    if error == 'type.call-label-required':
                        self.assertEqual(record['message'], "Argument requires name 'enabled'")
                        self.assertEqual(record['range'], dict(startLine=5, startColumn=36, endLine=5,
                                                               endColumn=41, startTokenIndex=28, endTokenIndex=29))
                        continue
                    self.assertIn("'trace'", record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (4, 9, 4, 13))

    def test_lazy_interpolation(self):
        self.check()

    def test_positional_enabled_requires_label(self):
        self.check(MAIN.replace('enabled: false', 'false'), error='type.call-label-required')

    def test_rejections(self):
        self.check(sink=SINK.replace('class Sink', 'class Other {}\nclass Sink').replace('lazy Object', 'lazy Other'),
                   error='type.call-no-match')
        self.check(MAIN.replace('Int n', 'native String n').replace('"n=#{n}"', 'n').replace('42', '"raw"'),
                   error='type.call-no-match')
