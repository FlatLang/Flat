"""An earlier caller sees the applied result of an expression-bodied method."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
VIEW = '''package probe
class View<T> {
    public construct(visible T item) {}
    public filter(keep(T x) -> Bool) => View<T>(item)
    public get() -> T { return item }
}
'''
MAIN = '''package probe
class Main {
    public static run(View<Int>? input) -> Int { let box = input; if (!box) return 0; return box.filter({ _ > 0 }).get(); }
    public static main() {
        let result = run(View(42))
        external js { console.log(#{result}); }
    }
}
'''


class InferredConstruction(unittest.TestCase):
    def check(self, main=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'View.flat'
            src.write_text(main)
            ext.write_text(VIEW)
            for i, order in enumerate(((src, ext), (ext, src))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         '42\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], error)
                    self.assertIn("'filter'", record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (3, 94, 3, 112))

    def test_chain(self):
        self.check()

    def test_callback_must_return_bool(self):
        self.check(MAIN.replace('_ > 0', '42'), error='type.call-no-match')
