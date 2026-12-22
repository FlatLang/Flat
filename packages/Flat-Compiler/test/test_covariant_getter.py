"""Covariant trait getters share dispatch only for proven result upcasts."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ITEM = """package probe
trait Cursor<E> { visible E next }
trait Source<T> { visible Cursor<T> iterator }
class Iter<B> implements Cursor<B> {
    public construct(visible B item) {}
    visible B next => item
}
"""
MAIN = """package probe
class Items<A> implements Source<A> {
    public construct(visible A value) {}
    visible Iter<A> iterator => Iter<A>(value)
}
class Main {
    public static main() {
        Source<Int> src = Items<Int>(42)
        let result = src.iterator.next
        external js { console.log(#{result}); }
    }
}
"""


class CovariantGetter(unittest.TestCase):
    def check(self, main=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Cursor.flat'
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
                    self.assertEqual(Path(record['source']).resolve(), src.resolve())
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error[2])

    def test_dispatch(self):
        self.check()

    def test_wrong_application(self):
        self.check(MAIN.replace('Iter<A> iterator => Iter<A>(value)', 'Iter<Bool> iterator => Iter<Bool>(false)'),
                   ('type.interface-result', "'iterator'", (4, 5, 4, 53)))

    def test_unrelated(self):
        self.check(MAIN.replace('Iter<A> iterator => Iter<A>(value)', 'A iterator => value'),
                   ('type.interface-result', "'iterator'", (4, 5, 4, 32)))
