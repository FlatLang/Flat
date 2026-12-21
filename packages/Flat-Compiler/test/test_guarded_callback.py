"""Check receiver flow, callback input prefixes and overload diagnostics together."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
BAG = '''package probe
class Item { public construct(visible Int number) {} }
class Bag<T> {
    public construct(visible T item) {}
    public any(test(T x, Int i, Bag<T> list) -> Bool) -> Bool { return test(item, 0, this) }
    OVERLOAD
}
'''
MAIN = '''package probe
class Main {
    public static check(Bag<Item>? input, Int key) -> Bool {
        let items = input
        if (!items) return false
        return items.any(CALLBACK)
    }
    public static main() {
        let result = check(Bag(Item(42)), 42)
        let absent = check(null, 42)
        external js { console.log(#{result}, #{absent}); }
    }
}
'''
PREDICATE = '(arg) => arg.number == key'


class GuardedCallback(unittest.TestCase):
    def check(self, callback, overload='', code=None, main_source=MAIN):
        source = main_source.replace('CALLBACK', callback)
        with tempfile.TemporaryDirectory() as tmp:
            bag, main = Path(tmp) / 'Bag.flat', Path(tmp) / 'Main.flat'
            bag.write_text(BAG.replace('OVERLOAD', overload))
            main.write_text(source)
            for i, inputs in enumerate(((bag, main), (main, bag))):
                with self.subTest(first=inputs[0].name):
                    out = Path(tmp) / f'program{i}.js'
                    result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=45)
                    log = result.stdout + result.stderr
                    if not code:
                        self.assertEqual(result.returncode, 0, log[-800:])
                        self.assertEqual(subprocess.check_output(['node', out], cwd=tmp,
                                         text=True, timeout=10), 'true false\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines()
                                  if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], code)
                    span = record['range']
                    line = source.splitlines()[5]
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (6, line.index('items') + 1, 6, len(line) + 1))

    def test_selects_compatible_contract(self):
        self.check(PREDICATE, 'public any(test(Int x) -> Bool) -> Bool { return false; }')

    def test_invalid_callbacks(self):
        for callback in ('(arg) => arg.missing == key', '(arg) => arg.number',
                         '(arg, i, list, extra) => true', '(Int arg) => true',
                         '(arg) => unused1 == key'):
            with self.subTest(callback=callback):
                self.check(callback, code='type.call-no-match')

    def test_ambiguous_prefix(self):
        self.check(PREDICATE, 'public any(test(T x, Int i) -> Bool) -> Bool { return false; }',
                   'type.call-ambiguous')

    def test_short_circuit_getter(self):
        source = MAIN.replace('if (!items)', 'if (!items || items.empty)')
        getter = 'visible Bool empty => false\n'
        self.check(PREDICATE, getter, main_source=source)
        self.check('(arg) => arg.number', getter, 'type.call-no-match', source)
        self.check('(Int arg) => true', getter, 'type.call-no-match', source)

    def test_chain_returns_receiver(self):
        source = MAIN.replace('-> Bool {', '-> Bag<Item> {').replace('if (!items) return false',
            'if (!items) return Bag(Item(0))').replace('return items.any(CALLBACK)',
            'return items:mark(items.any(CALLBACK))').replace('check(Bag(Item(42)), 42)',
            'check(Bag(Item(42)), 42).marked').replace('check(null, 42)', 'check(null, 42).marked')
        self.check(PREDICATE, 'visible var Bool marked = false\n public mark(Bool flag) -> Bool { marked = flag; return flag; }',
                   main_source=source)
