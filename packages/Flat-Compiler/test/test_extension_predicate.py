"""A consumer must not negate an unsettled extension return type."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
CLIENT = '''package app
import lib/Symbols
class ExternalHandler {
    public static check(String value) -> Bool { return !value.isSymbol(); }
    public static main() {
        let result = check("a")
        external js { console.log(#{result}); }
    }
}
'''
OWNER = 'package lib\nextension class Symbols { public isSymbol(String this) => ZHelper().predicate() }'
HELPER = 'package lib\nclass ZHelper { public predicate() => false }'


class ExtensionPredicate(unittest.TestCase):
    def check(self, client=CLIENT, owner=OWNER, helper=HELPER, *, token=None, invalid_type=False):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp, name + '.flat') for name in ('ExternalHandler', 'Symbols', 'ZHelper')]
            for path, text in zip(files, (client, owner, helper)):
                path.write_text(text)
            for index, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{index}.js')
                    result = subprocess.run(['node', CLI, '-target', 'es6', '-main', 'app/ExternalHandler',
                                             '-o', out, *order], cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if token is None and not invalid_type:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10), 'true\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    if invalid_type:
                        self.assertIn("Operator '!' is invalid for 'primitive:Int'", log)
                        continue
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(Path(record['source']).resolve(), files[0].resolve())
                    self.assertEqual(record['code'], 'type.call-no-match')
                    self.assertEqual(record['range'], dict(startLine=4, startColumn=57, endLine=4,
                                                          endColumn=62, startTokenIndex=token, endTokenIndex=token + 1))

    def test_inferred_predicate(self):
        self.check()

    def test_invalid_predicates(self):
        self.check(client=CLIENT.replace('import lib/Symbols', ''), token=17)
        self.check(owner=OWNER.replace('public ', ''), token=21)
        self.check(owner=OWNER.replace('String this', 'Int this'), token=21)
        self.check(client=CLIENT.replace('isSymbol()', 'isSymbol(1)'), token=21)
        self.check(helper=HELPER.replace('false', '3'), invalid_type=True)
