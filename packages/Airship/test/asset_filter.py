"""Run AssetService's dependency predicate through a built Flat compiler."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

AIRSHIP = Path(__file__).resolve().parents[1]
CLI = AIRSHIP.parent / 'Flat-Compiler/dist/es6/index.js'
SERVICE = AIRSHIP / 'src/flat/airship/services/AssetService.flat'
MAIN = '''package probe
class Main {
    public static check(Item item) -> Bool { return itemFILTER }
    public static main() {
        let a = check(Item(Package(Assets(true))))
        let b = check(Item(Package(Assets(false))))
        let c = check(Item())
        external { console.log(#{a}, #{b}, #{c}); }
    }
}
'''
# Like Airship.package, the field is declared Package but can be unset.
SUPPORT = {
    'Item': '''data class Item {
    visible Package package
    public filter(keep(Item x) -> Bool) -> Bool { return keep(this) }
}''',
    'Package': 'class Package { public construct(visible Assets assets) {} }',
    'Assets': 'class Assets { public construct(visible Bool isNotEmpty) {} }',
}


class AssetFilter(unittest.TestCase):
    def test_dependency_assets(self):
        actual = next(line.strip() for line in SERVICE.read_text().splitlines()
                      if '.filter(' in line and '.assets' in line)
        for call, end in [(actual, None), ('.filter({ _.package?.assets.isNotEmpty ?: false })', (107, 32)),
                          ('.filter({ _.package?.assets?.isNotEmpty })', (99, 30))]:
            for reverse in (False, True):
                with self.subTest(call=call, reverse=reverse), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    main = root / 'Main.flat'
                    main.write_text(MAIN.replace('FILTER', call))
                    files = [main]
                    for name, body in SUPPORT.items():
                        files.append(root / (name + '.flat'))
                        files[-1].write_text('package probe\n' + body + '\n')
                    if reverse:
                        files.reverse()
                    out = root / 'out.js'
                    result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main',
                                             '-o', out], cwd=root, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not end:
                        self.assertEqual(result.returncode, 0, log[-800:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         'true false false\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertFalse(Path(str(out) + '.flat-incremental.json.lock').exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'] and report['cleanupSettled'])
                    record, = report['records']
                    self.assertEqual(record['code'], 'type.call-no-match')
                    self.assertIn("No overload of 'filter'", record['message'])
                    self.assertEqual(Path(record['source']).resolve(), main.resolve())
                    self.assertEqual(record['range'], dict(startLine=3, startColumn=53, endLine=3,
                                                           endColumn=end[0], startTokenIndex=16, endTokenIndex=end[1]))


if __name__ == '__main__':
    unittest.main()
