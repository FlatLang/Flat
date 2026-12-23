"""Named constructor literals use the mapped collection element type."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ITEM = """package flat
class String { public construct(visible native String text) {} }
"""
MAIN = """package probe
class Option {
    public construct(visible String name, visible String[] aliases, Int: count = 0) {}
}
class Main {
    public static main() {
        let item = Option("--target", aliases: ["-t"])
        let result = item.aliases.count
        external js { console.log(#{result}); }
    }
}
"""


class NamedCollection(unittest.TestCase):
    def check(self, main=MAIN, item=ITEM, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'String.flat'
            src.write_text(main)
            ext.write_text(item)
            array = CLI.parents[2] / 'test-fixtures/field-array-literal/Array.flat'
            for i, order in enumerate(((src, ext, array), (array, ext, src))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         '1\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record["code"], error[0], record)
                    self.assertIn(error[1], record['message'])
                    self.assertEqual(Path(record['source']).resolve(), (src if item == ITEM else ext).resolve())
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error[2])

    def test_aliases(self):
        self.check()

    def test_wrong_element(self):
        self.check(main=MAIN.replace('"-t"', '42'),
                   error=('type.array-element-conversion', 'Array element', (7, 49, 7, 51)))

    def test_positional_literal_before_label(self):
        source = MAIN.replace('Int: count = 0', 'String?: description = null').replace(
            'aliases: ["-t"]', '["-t"], description: "tool"')
        self.check(source)
        self.check(source.replace('"-t"', '42'),
                   error=('type.array-element-conversion', 'Array element', (7, 40, 7, 42)))
        self.check(source.replace('"tool"', 'true'),
                   error=('type.call-no-match', "'Option'", (7, 20, 7, 65)))
