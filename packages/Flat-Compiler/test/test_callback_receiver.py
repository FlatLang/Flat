"""Exercise implicit callback receivers through generated ES6, not a native stub."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Item { public construct(visible Int number) {} public kind() -> Int => number }
class Bag<T> {
    public construct(visible T item) {}
    public any(test(T x, Int i, Bag<T> list) -> Bool) -> Bool { return test(item, 0, this) }
    OVERLOAD
}
class Main {
    public static check(Bag<Item> items) -> Bool { return items.any({ PREDICATE }) }
    public static main() {
        let result = check(Bag(Item(42)))
        external js { console.log(#{result}); }
    }
}
'''


class CallbackReceiver(unittest.TestCase):
    def check(self, predicate, expected, overload='', failure=False):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            out = src.with_suffix('.js')
            src.write_text(SOURCE.replace('PREDICATE', predicate).replace('OVERLOAD', overload))
            result = subprocess.run(['node', CLI, src, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                    cwd=tmp, text=True, capture_output=True, timeout=30)
            log = result.stdout + result.stderr
            if failure:
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out.exists())
                self.assertIn(expected, log)
            else:
                self.assertEqual(result.returncode, 0, log[-700:])
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10).strip(), expected)

    def test_member_receiver_and_named_alias(self):
        self.check('_.kind() == _x.number', 'true')
        self.check('_.kind() != _x.number', 'false')

    def test_invalid_candidates(self):
        for predicate in ('_.missing() == _x.number', '_.kind()', '_.kind(1) == _x.number'):
            with self.subTest(predicate=predicate):
                self.check(predicate, "No overload of 'any'", failure=True)

    def test_ambiguous_predicate(self):
        self.check('_.kind() == _x.number', "Call to 'any' is ambiguous",
                   'public any(test(T x, Int i) -> Bool) -> Bool { return test(item, 0) }', failure=True)
