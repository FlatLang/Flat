"""Imported extension receivers use actual inheritance edges, not name matching."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TOOLS = '''package flat/datastruct/list
extension class Tools {
    public read<T>(Source<T> this) -> View<T> { return View<T>(this) }
}
'''
MAIN = '''package flat/datastruct/list
trait Source<T> {}
class Array<T> implements Source<T> { public construct(visible T item) {}  }
class View<T> { public construct(visible Source<T> source) {} public present() -> Bool { return source != null } }
class Main {
    public static show(Array<Int>? input) -> Bool {
        let box = input
        if (!box) return false
        let text = "value=#{box.read().present()}"
        let result = box.read().present()
        external js { console.log(#{text}); }
        return result
    }
    public static main() {
        let answer = show(Array(42))
        external js { console.log(#{answer}); }
    }
}
'''


class ExtensionReceiver(unittest.TestCase):
    def check(self, main=MAIN, tools=TOOLS, defaults=True, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Tools.flat'
            src.write_text(main)
            ext.write_text(tools)
            opts = ['-default-static-import', 'flat/datastruct/list/Tools'] if defaults else []
            for i, order in enumerate(((src, ext), (ext, src))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, *opts, '-target', 'es6', '-main',
                                             'flat/datastruct/list/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         'value=true\ntrue\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], error)
                    self.assertIn("'read'", record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (9, 29, 9, 32))

    def test_applied_parent_and_guard(self):
        self.check()
        self.check(MAIN.replace('package flat/datastruct/list', 'package flat/datastruct/list\nimport static flat/datastruct/list/Tools'), defaults=False)

    def test_rejected_receivers(self):
        self.check(defaults=False, error='type.call-no-match')
        self.check(MAIN.replace('if (!box) return false', ''), error='type.call-no-match')
        self.check(MAIN.replace('let box', 'var box'), error='type.call-no-match')
        self.check(MAIN.replace('implements Source<T>', ''), error='type.call-no-match')
        self.check(tools=TOOLS.replace('public read', 'read'), error='type.call-no-match')
