"""Safe reads retain the declaring type arguments through inferred calls."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
PAIR = """package probe
class Pair<Key, Value> { public construct(public Key key, public Value value) {} }
"""
MAIN = """package probe
class Lookup<K, V> {
    public construct(visible Pair<K, V>? entry) {}
    public read(K key) -> V? { return getPair(key)?.value; }
    getPair(K key) => entry
}
class Main { public static main() {
    let hit = Lookup<Bool, Int>(Pair<Bool, Int>(true, 42)).read(true)
    let miss = Lookup<Bool, Int>(null).read(false) == null
    external { console.log(#{hit}, #{miss}); }
} }
"""
INDEX = """package probe
class Lookup<K, V> {
    public construct(visible Pair<K, V>? entry) {}
    this[K key] -> V? { get { return getPair(key)?.value; } }
    getPair(K key) => choose(key)
    choose(K key) => entry
}
class Main { public static main() {
    let hit = Lookup<Bool, Int>(Pair<Bool, Int>(true, 42))[true]
    let miss = Lookup<Bool, Int>(null)[false] == null
    external { console.log(#{hit}, #{miss}); }
} }
"""


class SafeAppliedField(unittest.TestCase):
    def check(self, main, pair=PAIR, error=None, span=(39, 58, 36, 42)):
        with tempfile.TemporaryDirectory() as tmp:
            src, model = Path(tmp, 'Main.flat'), Path(tmp, 'Pair.flat')
            src.write_text(main)
            model.write_text(pair)
            for first, second in ((src, model), (model, src)):
                with self.subTest(first=first.name, error=error):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main',
                                          'probe/Main', '-o', out], cwd=tmp, text=True, capture_output=True, timeout=90)
                    log = run.stdout + run.stderr
                    if not error:
                        self.assertEqual(run.returncode, 0, log[-600:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42 true\n')
                        continue
                    self.assertNotEqual(run.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(record['code'], error)
                    self.assertEqual(Path(record['source']).resolve(), src.resolve())
                    start, end, i, j = span
                    self.assertEqual(record['range'], dict(startLine=4, endLine=4, startColumn=start,
                                                           endColumn=end, startTokenIndex=i, endTokenIndex=j))

    def test_receiver(self):
        self.check(MAIN.replace('getPair(key)?.value', 'entry?.value'))
        self.check(MAIN.replace('getPair(K key) =>', 'getPair(K key) -> Pair<K, V>? =>'))
        self.check(MAIN)

    def test_indexer(self):
        self.check(INDEX)

    def test_contract(self):
        self.check(MAIN.replace('-> V?', '-> V'), error='type.return', span=(38, 57, 35, 41))
        self.check(MAIN.replace('-> V?', '-> K?'), error='type.return')
        self.check(MAIN, PAIR.replace('public Value', 'private Value'), 'binding.inaccessible-field')
