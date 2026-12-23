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
    def check(self, main=MAIN, error=None, contract=ITEM):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Cursor.flat'
            src.write_text(main)
            ext.write_text(contract)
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
                    self.assertEqual(result.returncode, 1, log[-900:])
                    self.assertFalse(out.exists())
                    report, = (json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], error[0])
                    self.assertEqual(record['message'], error[1])
                    self.assertEqual(Path(record['source']).resolve(), src.resolve())
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error[2])

    def test_dispatch(self):
        self.check()

    def test_concrete_owner(self):
        contract = 'package probe\ntrait Read<T> { public get() -> T }'
        main = """package probe
class Box implements Read<Int> {
    public get() -> Int => 42
}
class Main {
    public static main() {
        Read<Int> box = Box()
        let result = box.get()
        external js { console.log(#{result}); }
    }
}
"""
        self.check(main, contract=contract)
        self.check(main.replace('Int => 42', 'Bool => true'),
                   ('type.interface-result', "Invalid interface result for 'get'", (3, 5, 3, 33)), contract)

    def test_public_contract_visibility(self):
        contract = 'package probe\ntrait Check<T> { public probe(T value) -> Int }'
        main = """package probe
class Box<E> implements Check<E> {
    private probe(Bool value) -> Int => 0
    public probe(E value) -> Int => 42
}
class Main {
    public static main() {
        Check<Int> box = Box<Int>()
        let result = box.probe(1)
        external js { console.log(#{result}); }
    }
}
"""
        self.check(main, contract=contract)
        self.check(main.replace('public probe', 'private probe'),
                   ('type.interface-visibility', "Interface method 'probe' must be public", (4, 5, 4, 40)), contract)

    def test_wrong_application(self):
        self.check(MAIN.replace('Iter<A> iterator => Iter<A>(value)', 'Iter<Bool> iterator => Iter<Bool>(false)'),
                   ('type.interface-result', "Invalid interface result for 'iterator'", (4, 5, 4, 53)))

    def test_unrelated(self):
        self.check(MAIN.replace('Iter<A> iterator => Iter<A>(value)', 'A iterator => value'),
                   ('type.interface-result', "Invalid interface result for 'iterator'", (4, 5, 4, 32)))
