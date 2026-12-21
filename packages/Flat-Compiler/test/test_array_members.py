"""Array elements retain lexical member resolution and source spans."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ITEM = '''package probe
class Item {
    var Bool secret = true
    public construct(visible Bool ready, visible Int n) {}
    public sum(native_array Int[] data) -> Int { return data[0] + data[1] }
}
'''
MAIN = '''package probe
class Main {
    public static run(Item item) -> Int {
        return item.sum([item.ready ? item.n : 0, item.n])
    }
    public static main() {
        let a = run(Item(true, 21))
        let b = run(Item(false, 21))
        external js { console.log(#{a}, #{b}); }
    }
}
'''


class ArrayMembers(unittest.TestCase):
    def check(self, main=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Item.flat'
            src.write_text(main)
            ext.write_text(ITEM)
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
                                         '42 21\n')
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

    def test_conditions(self):
        self.check()

    def test_rejections(self):
        self.check(MAIN.replace('item.ready', 'item.missing'),
                   ('binding.unresolved-member', "'missing'", (4, 26, 4, 38)))
        self.check(MAIN.replace('item.ready', 'item.secret'),
                   ('binding.inaccessible-field', "'secret'", (4, 26, 4, 37)))
