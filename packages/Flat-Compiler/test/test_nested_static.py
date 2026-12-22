"""Nested static reads use the selected owner unless a lexical value shadows it."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TOKEN = '''package model
class Token {
    class Type { visible static Int CODE = 11 }
}
'''
MAIN = '''package app
import model/Token
class Main {
    public static read() -> Int { return Token.Type.CODE; }
    public static shadow(Box Token) -> Int { return Token.Type.CODE; }
    public static main() {
        let a = read()
        let b = shadow(Box(Tag(23)))
        let c = Holder(Box(Tag(37))).read()
        external js { console.log(#{a}, #{b}, #{c}); }
    }
}
'''
FILES = {
    'Other': 'package model\nclass Other { class Type { visible static Int CODE = 99 } }',
    'Tag': 'package app\ndata class Tag { visible Int CODE }',
    'Box': 'package app\ndata class Box { visible Tag Type }',
    'Holder': '''package app
import model/Token
class Holder {
    public construct(visible Box Token) {}
    public read() -> Int { return Token.Type.CODE; }
}
''',
}


class NestedStatic(unittest.TestCase):
    def check(self, main=MAIN, token=TOKEN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, text in dict(FILES, Token=token, Main=main).items():
                path = Path(tmp, name + '.flat')
                path.write_text(text)
                files.append(path)
            for i, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{i}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'app/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'], log[-650:])
                        self.assertEqual(report['diagnosticCount'], 1)
                        record, = report['records']
                        self.assertEqual(Path(record['source']).resolve(), files[-1].resolve())
                        code, first, column, start, end = error
                        self.assertEqual(record['code'], code)
                        self.assertEqual(record['range'], dict(startLine=4, endLine=4, startColumn=first,
                                                               endColumn=column, startTokenIndex=start, endTokenIndex=end))
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '11 23 37\n')

    def test_owner_and_shadowing(self):
        self.check()

    def test_strict_owner_and_visibility(self):
        for before, after, code, column, end in [
            ('visible static', 'static', 'binding.inaccessible-field', 57, 23),
            ('visible static', 'visible', 'binding.unresolved-member', 57, 23),
            ('class Type', 'private class Type', 'binding.import-private', 52, 21),
            # Token resolves via the import; only Token.Type is missing.
            ('class Type', 'class Different', 'binding.unresolved-member', 52, 21),
            ('CODE', 'MISSING', 'binding.unresolved-member', 57, 23),
        ]:
            with self.subTest(after=after):
                self.check(token=TOKEN.replace(before, after), error=(code, 42, column, 18, end))
        self.check(main=MAIN.replace('import model/Token', ''),
                   error=('binding.unresolved-reference', 42, 47, 14, 15))
        self.check(main=MAIN.replace('read()', 'read(Int Token)', 1).replace('a = read()', 'a = read(0)'),
                   error=('binding.unresolved-member', 51, 61, 20, 23))
