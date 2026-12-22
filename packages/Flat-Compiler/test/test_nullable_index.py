"""Nullable indexed lookup retains the declared result across source boundaries."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ITEM = """package probe
class Entry { visible Int value = 42 }
class Root {
    public construct(visible Entry item) {}
    this[Int key] -> Entry? {
        get {
            if (key == 0) return null
            return item
        }
    }
}
"""
MAIN = """package probe
class Main {
    public static main() {
        let root = Root(Entry());
        let found = root[1]
        let missing = root[0] == null
        if (found) {
            let result = found.value
            external js { console.log(#{result}, #{missing}); }
        }
    }
}
"""


class NullableIndex(unittest.TestCase):
    def check(self, main=MAIN, item=ITEM, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Root.flat'
            src.write_text(main)
            ext.write_text(item)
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
                                         '42 true\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record["code"], error[0], record)
                    self.assertIn(error[1], record['message'])
                    self.assertEqual(Path(record['source']).resolve(), (src if item == ITEM else ext).resolve())
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error[2])

    def test_lookup(self):
        self.check()

    def test_repeated_suffix(self):
        self.check(item=ITEM.replace('Entry?', 'Entry??'),
                   error=('invalid-braced-member', "'?'", (5, 28, 5, 31)))

    def test_missing_proof(self):
        self.check(main=MAIN.replace('let found', 'Entry found'),
                   error=('binding.local-initializer-type', 'found', (5, 9, 5, 30)))

    def test_nonnullable(self):
        self.check(item=ITEM.replace('Entry?', 'Entry'),
                   error=('type.return', 'getAt', (7, 34, 7, 38)))
