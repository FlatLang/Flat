"""Instance method references consume a checked prefix and capture the lexical owner."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ITEM = '''package probe
class Bag<E> {
    public construct(visible E item) {}
    public each(fn(E x, Int i, Bag<E> bag)) { fn(item, 0, this) }
}
'''
MAIN = '''package probe
class Main {
    visible var Int total = 0
    validate(Int n) { total = n }
    public run(Bag<Int> items) {
        items.each(validate)
    }
    public static main() {
        let owner = Main()
        owner.run(Bag<Int>(42))
        let result = owner.total
        external js { console.log(#{result}); }
    }
}
'''


class InstanceReference(unittest.TestCase):
    def check(self, main=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Bag.flat'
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
                                         '42\n')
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

    def test_prefix(self):
        self.check()

    def test_invalid(self):
        for method in ('validate(Bool n) {}', 'validate(Int n) -> Int { return n }',
                       'validate(Int n, Int i, Bag<Int> bag, Int extra) {}'):
            self.check(MAIN.replace('validate(Int n) { total = n }', method),
                       ('type.call-no-match', "'each'", (6, 9, 6, 29)))
