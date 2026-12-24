"""A generic read selects the root declaration, not a concrete instantiation."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
READER = '''package probe
class Reader<K> {
    public read(K key) -> Long => key.hashCodeLong
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let n = Reader<Key>().read(Key())
        external js { console.log(#{n}); }
    }
}
'''
ROOT = 'package flat\nclass Object { visible Long hashCodeLong => 0 }\n'
KEY = 'package probe\nclass Key extends Object { override public Long hashCodeLong => 37 }\n'


class GenericRootGetter(unittest.TestCase):
    def check(self, root, key, expected=None, reader=READER, error='binding.unresolved-member'):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, text in [('Reader', reader), ('Object', root), ('Key', key), ('Main', MAIN)]:
                if text:
                    path = Path(tmp) / f'{name}.flat'
                    path.write_text(text)
                    files.append(path)
            for i, order in enumerate((files, files[::-1])):
                with self.subTest(root=root, first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if expected is not None:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         f'{expected}\n')
                        continue
                    self.assertEqual(result.returncode, 1, log[-900:])
                    self.assertFalse(out.exists())
                    self.assertFalse(Path(str(out) + '.flat-incremental.json').exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], error, record)
                    offset = int('K? key' in reader)
                    prefix = 'nullable:' if offset else ''
                    if error == 'binding.ambiguous-member':
                        self.assertEqual(record['message'], "Ambiguous getter 'hashCodeLong'")
                    else:
                        self.assertIn(f"Unknown member 'hashCodeLong' on '{prefix}generic-parameter:", record['message'])
                    self.assertEqual(Path(record['source']).resolve(), files[0].resolve())
                    self.assertEqual(record['range'], dict(startLine=3, endLine=3, startColumn=35 + offset,
                                                           endColumn=51 + offset, startTokenIndex=17 + offset,
                                                           endTokenIndex=20 + offset))

    def test_dispatch(self):
        self.check(ROOT, KEY, 37)
        self.check(ROOT.replace('visible', 'public').replace('hashCodeLong', 'rank'),
                   'package probe\nclass Key extends Object {}', 0, READER.replace('hashCodeLong', 'rank'))

    def test_rejected(self):
        for root in (None, ROOT.replace('flat\n', 'probe\n'), 'package flat\nclass Object {}',
                     ROOT.replace('visible', 'private'), ROOT.replace('visible', 'public static'),
                     ROOT.replace('visible Long hashCodeLong', 'public hashCodeLong() -> Long')):
            self.check(root, 'package probe\nclass Key {}')

    def test_nullable_parameter_is_not_upcast(self):
        self.check(ROOT, KEY, reader=READER.replace('K key', 'K? key'))

    def test_duplicate_root_getters(self):
        root = ROOT.replace('0 }', '0\n    public Long hashCodeLong => 7 }')
        self.check(root, 'package probe\nclass Key {}', error='binding.ambiguous-member')
