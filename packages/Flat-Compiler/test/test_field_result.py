"""Map callback sees the declared storage type of a guarded fallback."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
BAG = '''package probe
class Bag<T> {
    public construct(visible T item) {}
    public map<R>(fn(T x, Int i, Bag<T> bag) -> R) -> R { return fn(item, 1, this) }
}
'''
MAIN = '''package probe
class Main {
    public construct(visible Int number) {}
    static adjust(Int value, Bool more, Int delta = 1) -> Main { return Main(more ? value + delta : value) }
    public run(Bag<Main> items, Bool enabled) -> Main {
        return items.map({ adjust(_x.read(), _i > 0 && enabled) })
    }
    public read() => number { if (number < 0) return 0 }
    public static main() {
        let item = Main(41)
        let result = item.run(Bag(item), true).number
        external js { console.log(#{result}); }
    }
}
'''


class FieldResult(unittest.TestCase):
    def check(self, main=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Bag.flat'
            src.write_text(main)
            ext.write_text(BAG)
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
                    self.assertIn("'map'", record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (6, 16, 6, 67))

    def test_promoted_fallback(self):
        self.check()

    def test_rejected_arguments(self):
        self.check(MAIN.replace('adjust(Int value', 'adjust(Bool value').replace('more ? value + delta : value', 'delta'), error='type.call-no-match')
        self.check(MAIN.replace('read() => number { if (number < 0) return 0 }', 'read() => missing'), error='type.call-no-match')
