"""Named text is stored in the inherited slot, not the next positional slot."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCES = {
    'String': '''package flat
class String { public construct(visible native String text) {} }
''',
    'Location': '''package model
data class Location { visible Int line }
''',
    'Lexeme': '''package model
data class Lexeme { visible String value
    visible Location location }
''',
    'Token': '''package model
data class Token extends Lexeme {
    visible Int type
    class Type { visible static Int IDENTIFIER = 7 }
}
''',
    'Main': '''package app
import model/Token
class Main {
    public static main() {
        let token = Token(type: Token.Type.IDENTIFIER, value: "package")
        let value = token.value.text
        let kind = token.type
        let place = token.location
        external js { console.log(#{value}, #{kind}, #{place} === null); }
    }
}
''',
}


class NamedText(unittest.TestCase):
    def check(self, sources, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, text in sources.items():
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
                        report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                        if isinstance(error, str):
                            self.assertIn(error, report['terminalFailure'])
                            continue
                        self.assertTrue(report['complete'], log[-650:])
                        record, = report['records']
                        self.assertEqual(record['code'], error[0])
                        self.assertEqual(Path(record['source']).resolve(), files[-1].resolve())
                        self.assertEqual(record['range'], error[1])
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         'package 7 true\n')

    def check_main(self, old, new, error=None):
        self.check(dict(SOURCES, Main=SOURCES['Main'].replace(old, new)), error)

    def test_inherited_literal(self):
        self.check(SOURCES)
        self.check_main('type: Token.Type.IDENTIFIER, value: "package"',
                        'value: "package", type: Token.Type.IDENTIFIER')

    def test_invalid_slots(self):
        for old, new in [('"package"', 'false'), ('value:', 'unknown:'), ('Token.Type.IDENTIFIER', 'false'),
                         ('"package"', '"package", location: 1')]:
            with self.subTest(replacement=new):
                self.check_main(old, new, "No overload of 'Token' accepts the supplied receiver and arguments")

    def test_input_ranges(self):
        for old, new, code, col, end, first, last in [
                ('IDENTIFIER', 'OTHER', 'binding.unresolved-member', 33, 49, 22, 27),
                ('"package"', 'missing', 'binding.unresolved-reference', 63, 70, 30, 31),
                ('type:', 'value:', 'invalid-expression-syntax', 57, 62, 28, 29),
                ('"package"', '"package", location: missing', 'binding.unresolved-reference', 84, 91, 34, 35)]:
            with self.subTest(replacement=new):
                self.check_main(old, new, (code, dict(startLine=5, startColumn=col, endLine=5, endColumn=end,
                                                      startTokenIndex=first, endTokenIndex=last)))
