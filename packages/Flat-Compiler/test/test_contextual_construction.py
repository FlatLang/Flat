"""Context applies omitted owner arguments, never explicit or unrelated ones."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAP = '''package probe
class Table<K, V> {
    visible Int size
    public construct(Int size = 5) { this.size = size }
    public construct(Table<K, V> source) { size = source.size + 1 }
}
'''
MAIN = '''package probe
class Main {
    visible Table<String, Main> packages = Table()
    visible Table<String, String> properties
    public construct(Table<String, String> options = Table()) {
        this.properties = Table(options)
    }
    public static main() {
        let one = Main()
        let two = Main(Table<String, String>(9))
        let a = one.packages
        let b = two.packages
        let x = one.properties.size
        let y = two.properties.size
        external js { console.log(#{a} !== #{b}, #{x}, #{y}); }
    }
}
'''


class ContextualConstruction(unittest.TestCase):
    def check(self, source, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            main, table = Path(tmp) / 'Main.flat', Path(tmp) / 'Table.flat'
            main.write_text(source)
            table.write_text(MAP)
            for first, second in [(main, table), (table, main)]:
                with self.subTest(first=first.name):
                    out = first.with_suffix('.js')
                    result = subprocess.run(['node', CLI, first, second, '-target', 'es6',
                                             '-main', 'probe/Main', '-o', out], cwd=tmp,
                                            capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(error, log[-1500:])
                        self.assertFalse(out.exists())
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], cwd=tmp,
                                         text=True, timeout=10), 'true 6 10\n')

    def test_field_default_and_copy(self):
        self.check(MAIN)

    def test_wrong_application(self):
        self.check(MAIN.replace('packages = Table()', 'packages = Table<String, String>()'), 'cannot convert')
        self.check(MAIN.replace('options = Table()', 'options = Table(false)'), 'overload')
        self.check(MAIN.replace('Table(options)', 'Table<String, Main>(options)'), 'overload')
        self.check(MAIN.replace('Table(options)', 'Table(false)'), 'overload')
