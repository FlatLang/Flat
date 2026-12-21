"""Typed empty field initializers resolve independently of source order."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'


class EmptyArrayField(unittest.TestCase):
    def check_fields(self, declared=True, items='Item', raw='Item', error=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main = root / 'Main.flat'
            main.write_text('''package probe
class Holder {
    visible var Item[] items = ITEMS[]
    visible native_array var Item[] raw = RAW[]
    public construct() {}
}
class Main {
    public static main() {
        let one = Holder()
        let two = Holder()
        let a = one.items
        let b = two.items
        let r = one.raw
        external js { console.log(#{a} !== #{b}, Array.isArray(#{a}), Array.isArray(#{r}), #{r}.length); }
    }
}
'''.replace('ITEMS', items).replace('RAW', raw))
            types = root / 'Item.flat'
            types.write_text('package probe\nclass Item {}\n')
            other = root / 'Other.flat'
            other.write_text('package probe\nclass Other {}\n')
            sources = [main, types, other]
            if declared:
                array = root / 'Array.flat'
                array.write_text('package probe\nclass Array<E> { public construct() {} }\n')
                sources.append(array)
            for inputs in [sources, sources[::-1]]:
                with self.subTest(first=inputs[0].name, declared=declared, items=items, raw=raw):
                    out = inputs[0].with_suffix('.js')
                    result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=root, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(error, log)
                        self.assertFalse(out.exists())
                    else:
                        self.assertEqual(result.returncode, 0, log[-800:])
                        expected = 'true false true 0\n' if declared else 'true true true 0\n'
                        self.assertEqual(subprocess.check_output(['node', out], cwd=root,
                                         text=True, timeout=10), expected)

    def test_fresh_storage(self):
        self.check_fields()
        self.check_fields(declared=False)

    def test_explicit_element_is_not_inferred_from_destination(self):
        self.check_fields(items='Other', error='type.primitive-conversion')
        self.check_fields(raw='Other', error='type.primitive-conversion')
        self.check_fields(items='Missing', error='binding.type-unresolved: Missing')
