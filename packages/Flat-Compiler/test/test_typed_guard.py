"""Exercise typed declaration guards through the public ES6 compiler and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SOURCE = '''package probe
class Item {
    public construct(visible Int code) {}
    public getArg(Int value) -> Item {
        external js { console.log(#{value}); }
        return this
    }
}
class Main {
    static find(Item? lastUsed) -> Item {
        if (Item childArg = lastUsed?.getArg(7)) return childArg
        return Item(0)
    }
    public static main() {
        let original = Item(42)
        let present = find(original)
        let absent = find(null)
        let code = absent.code
        external js { console.log(#{present} === #{original}, #{code}); }
    }
}
'''


class TypedGuardTests(unittest.TestCase):
    def compile_guard(self, source, folder):
        src = Path(folder) / 'Main.flat'
        src.write_text(source)
        out = Path(folder) / 'main.js'
        result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                 '-main', 'probe/Main', '-o', out], cwd=folder, capture_output=True,
                                text=True, timeout=90)
        return result, out

    def test_safe_call_once_and_branch_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, out = self.compile_guard(SOURCE, tmp)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '7\ntrue 0\n')

    def test_mismatch_and_scope(self):
        for source, diagnostic in [
            (SOURCE.replace('Item childArg', 'Bool childArg'), 'initializer type mismatch'),
            (SOURCE.replace('return Item(0)', 'return childArg'), 'childArg'),
        ]:
            with self.subTest(diagnostic=diagnostic), tempfile.TemporaryDirectory() as tmp:
                result, out = self.compile_guard(source, tmp)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(out.exists())
