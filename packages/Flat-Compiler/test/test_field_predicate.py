"""Field receivers must wait for inferred predicates without bypassing call checks."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ENGINE = '''package app
import lib/Quotes
class LexerEngine {
    public classify(Lexeme lexeme) -> Int {
        if (lexeme.value.isSurroundedByQuotes()) return 1
        return 0
    }
    public static main() {
        let n = LexerEngine().classify(Lexeme("a"))
        external js { console.log(#{n}); }
    }
}
'''
LEXEME = 'package app\ndata class Lexeme { visible String value }'
QUOTES = 'package lib\nextension class Quotes { public isSurroundedByQuotes(String this) => ZHelper().predicate() }'
HELPER = 'package lib\nclass ZHelper { public predicate() => true }'


class FieldPredicate(unittest.TestCase):
    def check(self, engine=ENGINE, quotes=QUOTES, helper=HELPER, *, error=None, start=20):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp, name + '.flat') for name in ('LexerEngine', 'Lexeme', 'Quotes', 'ZHelper')]
            for path, text in zip(files, (engine, LEXEME, quotes, helper)):
                path.write_text(text)
            for index, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{index}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'app/LexerEngine', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '1\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(Path(record['source']).resolve(), files[0].resolve())
                    self.assertEqual(record['code'], error)
                    condition = error == 'type.conditional-condition'
                    self.assertEqual(record['range'], dict(startLine=5, startColumn=13, endLine=5,
                                                          endColumn=48 if condition else 25, startTokenIndex=start,
                                                          endTokenIndex=start + (7 if condition else 3)))

    def test_inferred_condition(self):
        self.check()

    def test_invalid_conditions(self):
        mismatch = 'type.call-no-match'
        self.check(engine=ENGINE.replace('import lib/Quotes', ''), error=mismatch, start=16)
        self.check(engine=ENGINE.replace('Quotes()', 'Quotes(1)'), error=mismatch)
        self.check(engine=ENGINE.replace('lexeme.value', 'lexeme.other'), error='binding.unresolved-member')
        self.check(quotes=QUOTES.replace('public ', ''), error=mismatch)
        self.check(quotes=QUOTES.replace('String this', 'Int this'), error=mismatch)
        self.check(helper=HELPER.replace('true', '3'), error='type.conditional-condition')
