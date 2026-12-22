"""Implicit data constructors forward inherited slots without changing ownership."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCES = {
    'Location': 'package positions\ndata class Location { visible Int line }',
    'Lexeme': '''package model
import positions/Location
data class Lexeme {
    visible String value
    visible data_tostring_ignore Location location
    public data_ignore var Int cached
}
''',
    'Token': 'package model\ndata class Token extends Lexeme { visible Int type }',
    'Main': '''package probe
import model/Token
import positions/Location
class Main {
    public static main() {
        let token = Token(value: "word", type: 7, location: Location(line: 3))
        let second = Token("next", Location(5), 9)
        let empty = Token(type: 11)
        let a = token.value
        let b = token.location.line
        let c = token.type
        let d = second.value
        let e = second.location.line
        let f = second.type
        let g = empty.location
        let h = empty.type
        external js { console.log(#{a}, #{b}, #{c}, #{d}, #{e}, #{f}, #{g} === null, #{h}); }
    }
}
''',
}


class InheritedData(unittest.TestCase):
    def check(self, sources, error=None, expected='word 3 7 next 5 9 true 11\n'):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, text in sources.items():
                path = Path(tmp, name + '.flat')
                path.write_text(text)
                files.append(path)
            for i, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{i}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main', '-o', out],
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
                        self.assertEqual(record['code'], 'type.call-no-match')
                        self.assertEqual(Path(record['source']).resolve(), files[-1].resolve())
                        self.assertEqual(record['range'], error)
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         expected)

    def test_explicit_data_parent(self):
        parent = SOURCES['Lexeme'].replace('public data_ignore var Int cached', '''public data_ignore var Int cached
    public construct(String value, Location location) {
        this.value = value
        this.location = location
        external js { console.log('parent'); }
    }''')
        sources = dict(SOURCES, Lexeme=parent)
        self.check(sources, expected='parent\nparent\nparent\nword 3 7 next 5 9 true 11\n')
        for args, column, token in [('true, Location(5), 9', 49, 55), ('"next", 1, 9', 41, 52),
                                    ('"next", Location(5), false', 55, 55), ('"next", Location(5), 9, 0', 54, 57)]:
            with self.subTest(args=args):
                main = SOURCES['Main'].replace('"next", Location(5), 9', args)
                self.check(dict(sources, Main=main), dict(startLine=7, startColumn=22, endLine=7,
                                                         endColumn=column, startTokenIndex=44, endTokenIndex=token))

    def test_named_and_positional(self):
        self.check(SOURCES)

    def test_invalid_inputs(self):
        for args, column, token in [('true, Location(5), 9', 49, 55), ('"next", 1, 9', 41, 52),
                                    ('"next", Location(5), false', 55, 55), ('"next", Location(5), 9, 0', 54, 57)]:
            with self.subTest(args=args):
                main = SOURCES['Main'].replace('"next", Location(5), 9', args)
                self.check(dict(SOURCES, Main=main), dict(startLine=7, startColumn=22, endLine=7,
                                                         endColumn=column, startTokenIndex=44, endTokenIndex=token))

    def test_non_inputs_and_explicit_constructors(self):
        failure = "No overload of 'Token' accepts the supplied receiver and arguments"
        for args in ('cached: 7', 'location: 1'):
            with self.subTest(args=args):
                self.check(dict(SOURCES, Main=SOURCES['Main'].replace('"next", Location(5), 9', args)), failure)
        self.check(dict(SOURCES, Token=SOURCES['Token'].replace('data class', 'class')), failure)
        self.check(dict(SOURCES, Token=SOURCES['Token'].replace('visible Int type',
                                                               'public construct(visible Int type) {}')), failure)
