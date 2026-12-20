"""Inferred text on an owner implementing a nested generic trait application."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TABLE = '''package probe
class Table<K, V> implements Sequence<Pair<K, V>> {
    public construct(visible Int number) {}
    public label() => "entry:#number"
    public echo<K>(K x) -> K => x
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let table = Table<Int, Bool>(7)
        let text = table.label()
        external js { console.log(#{text}); }
    }
}
'''


class GenericTextTests(unittest.TestCase):
    def check_table(self, table, expected=None, missing=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, source in [('Table', table), ('Main', MAIN), ('Pair', 'package probe\nclass Pair<A, B> {}'),
                                 ('Sequence', 'package probe\ntrait Sequence<E> {}')]:
                path = Path(tmp) / f'{name}.flat'
                path.write_text(source)
                files.append(path)
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=90)
                log = result.stdout + result.stderr
                if missing:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    record, = next(json.loads(line)['records'] for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertEqual((record['code'], record['message']), ('binding.type-unresolved', missing))
                    self.assertTrue(files[0].samefile(record['source']))
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (2, 1, 6, 2))
                else:
                    self.assertEqual(result.returncode, 0, log[-1200:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)

    def test_scoped_inferred_returns(self):
        self.check_table(TABLE, 'entry:7\n')
        self.check_table(TABLE.replace('entry:#number', 'entry'), 'entry\n')

    def test_unbound_trait_arguments_cannot_borrow_method_parameters(self):
        self.check_table(TABLE.replace('Table<K, V>', 'Table<A, V>'), missing='K')
        self.check_table(TABLE.replace('Pair<K, V>', 'Pair<K, Missing>'), missing='Missing')


if __name__ == '__main__':
    unittest.main()
