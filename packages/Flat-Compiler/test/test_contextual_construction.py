"""Context applies omitted owner arguments, never explicit or unrelated ones."""
import json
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
    def check(self, source, error=None, library=MAP, expected='true 6 10\n', span=None):
        with tempfile.TemporaryDirectory() as tmp:
            main, table = Path(tmp) / 'Main.flat', Path(tmp) / 'Table.flat'
            main.write_text(source)
            table.write_text(library)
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
                        if span:
                            report = next(json.loads(row) for row in log.splitlines() if 'diagnostics.v1' in row)
                            self.assertTrue(report['complete'])
                            record, = report['records']
                            self.assertEqual(record['code'], error)
                            self.assertEqual(Path(record['source']).resolve(), main.resolve())
                            line, start, end, first_token, last = span
                            self.assertEqual(record['range'], dict(startLine=line, endLine=line, startColumn=start,
                                endColumn=end, startTokenIndex=first_token, endTokenIndex=last))
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], cwd=tmp,
                                         text=True, timeout=10), expected)

    def test_field_default_and_copy(self):
        self.check(MAIN)

    def test_wrong_application(self):
        self.check(MAIN.replace('packages = Table()', 'packages = Table<String, String>()'), 'cannot convert')
        self.check(MAIN.replace('options = Table()', 'options = Table(false)'), 'overload')
        self.check(MAIN.replace('Table(options)', 'Table<String, Main>(options)'), 'overload')
        self.check(MAIN.replace('Table(options)', 'Table(false)'), 'overload')

    def test_declared_local_without_element_evidence(self):
        library = """package probe
class Box<T> {
    public construct(visible Int size, Int capacity = size) {}
    public echo(T item) -> T { return item; }
}
"""
        client = """package probe
class Main {
    public static main() {
        Box<Char> box = Box(1)
        let ok = box.echo('x') == 'x'
        let size = box.size
        external { console.log(#{ok}, #{size}); }
    }
}
"""
        self.check(client, library=library, expected='true 1\n')
        self.check(client.replace('Box(1)', 'Box<Int>(1)'), 'binding.local-initializer-type',
                   library=library, span=(4, 9, 36, 11, 24))
        self.check(client.replace('Box(1)', 'Box(null)'), 'type.call-no-match',
                   library=library, span=(4, 25, 34, 17, 21))
        self.check(client.replace("echo('x')", 'echo(false)'), 'type.call-no-match',
                   library=library, span=(5, 18, 21, 24, 25))
