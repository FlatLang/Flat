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


PAIR_BAG = '''package probe
class Pair<Key, Value> { public construct(public Key key, public Value value) {} }
class Bag<T> {
    public construct(visible T item) {}
    public forEach(func(T x, Int i, Bag<T> array)) => this { func(item, 0, this) }
}
'''
TABLE = '''package probe
class Table<K, V> {
    visible var Int count = 0
    public construct(Bag<Pair<K, V>> entries) {
        entries.forEach({ add(_x.key, _x.value) })
    }
    public add(K key, V value) { count++ }
    public add(Pair<K, V> pair) { count++ }
}
class Main { public static main() {
    let entries = Bag<Pair<Int, Bool>>(Pair<Int, Bool>(7, true))
    let n = Table<Int, Bool>(entries).count
    external { console.log(#{n}); }
} }
'''


class FieldResult(unittest.TestCase):
    def check(self, main=MAIN, error=None, *, bag=BAG, output=42, rejected=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Bag.flat'
            src.write_text(main)
            ext.write_text(bag)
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
                                         f'{output}\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], error)
                    if rejected:
                        end, first, last = rejected
                        self.assertIn("'forEach'", record['message'])
                        self.assertEqual(Path(record['source']).resolve(), src.resolve())
                        self.assertEqual(record['range'], dict(startLine=5, endLine=5, startColumn=9,
                                                               endColumn=end, startTokenIndex=first, endTokenIndex=last))
                        continue
                    self.assertIn("'map'", record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (6, 16, 6, 67))

    def test_promoted_fallback(self):
        self.check()

    def test_rejected_arguments(self):
        self.check(MAIN.replace('adjust(Int value', 'adjust(Bool value').replace('more ? value + delta : value', 'delta'), error='type.call-no-match')
        self.check(MAIN.replace('read() => number { if (number < 0) return 0 }', 'read() => missing'), error='type.call-no-match')

    def test_applied_constructor_callback(self):
        self.check(TABLE, bag=PAIR_BAG, output=1)

    def test_unit_callback_evaluates_value_returning_insert_once(self):
        source = TABLE.replace('add(K key, V value) { count++ }',
                               'add(K key, V value) -> V { count++; return value; }')
        self.check(source, bag=PAIR_BAG, output=1)
        self.check(source.replace('_x.key, _x.value', '_x.value, _x.key'), error='type.call-no-match',
                   bag=PAIR_BAG, rejected=(51, 31, 48))
        adapted = source.replace('add(_x.key, _x.value)', 'insertEntry(_)').replace(
            '    public add(K key', '    insertEntry(Pair<K, V> pair) { add(pair.key, pair.value) }\n    public add(K key')
        self.check(adapted, bag=PAIR_BAG, output=1)

    def test_applied_callback_rejects_wrong_inputs(self):
        for source, span in [
            (TABLE.replace('_x.key, _x.value', '_x.value, _x.key'), (51, 31, 48)),
            (TABLE.replace('_x.value', '_i'), (45, 31, 46)),
            (TABLE.replace('Pair<K, V>> entries', 'Pair<K?, V>> entries')
                  .replace('Pair<Int, Bool>', 'Pair<Int?, Bool>'), (51, 32, 49)),
            (TABLE.replace('add(K key', 'add(Int key').replace('_x.key', 'null'), (49, 31, 46)),
        ]:
            self.check(source, error='type.call-no-match', bag=PAIR_BAG, rejected=span)
