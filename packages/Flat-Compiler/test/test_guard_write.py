"""A guarded receiver stays present across member writes."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ITEM = '''package probe
class Item {
    visible var Bool enabled = false
    var Bool hidden = false
    public touch() {}
}
'''
MAIN = '''package probe
class Main {
    public static run(Item? input) -> Bool {
        if (let arg = input) {
            arg.touch()
            arg.enabled = true
            return arg.enabled
        }
        return false
    }
    public static main() {
        let item = Item()
        let a = run(item)
        let b = run(null)
        let changed = item.enabled
        external js { console.log(#{a}, #{b}, #{changed}); }
    }
}
'''


class GuardWrite(unittest.TestCase):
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
                                         'true false true\n')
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

    def test_snapshot(self):
        self.check()

    def test_invalid_targets(self):
        for target, code in [('input.enabled', 'binding.unresolved-member'),
                             ('arg.hidden', 'binding.inaccessible-field'),
                             ('arg.missing', 'binding.unresolved-member')]:
            self.check(MAIN.replace('arg.enabled =', target + ' ='),
                       (code, target.split('.')[1], (6, 13, 6, 13 + len(target))))
