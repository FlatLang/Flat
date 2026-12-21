"""Switch assignments must wait for the applicable imported extension result."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ENGINE = '''package app
import lib/Quotes
class Engine {
    public static scan(String contents, Char c) -> Int {
        var Int index = 2
        switch c {
            '(' => index = contents.findEndingMatch(index, '(', ')')
        }
        return index
    }
    public static main() {
        let n = scan("test", '(')
        external js { console.log(#{n}); }
    }
}
'''
QUOTES = '''package lib
extension class Quotes {
    public findEndingMatch(String this, Int index, Char start, Char end, Int direction = 1) => ZHelper().finish(index, direction)
    public findEndingMatch(String this, Int index, String start, String end) -> Int { return 99; }
}
'''
ZHELPER = '''package lib
class ZHelper { public finish(Int index, Int direction) => index + direction }
'''


class SwitchExtension(unittest.TestCase):
    def check(self, engine=ENGINE, quotes=QUOTES, helper=ZHELPER, *, error=None, span=(36, 34, 35)):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp, name + '.flat') for name in ('Engine', 'Quotes', 'ZHelper')]
            for path, text in zip(files, (engine, quotes, helper)):
                path.write_text(text)
            for index, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{index}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'app/Engine', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '3\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    if error == 'assignment':
                        self.assertIn("Assignment value type mismatch for 'index' at 32..44: primitive:Bool -> primitive:Int",
                                      report['terminalFailure'])
                        continue
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(Path(record['source']).resolve(), files[0].resolve())
                    self.assertEqual(record['code'], error)
                    end, first, last = span
                    self.assertEqual(record['range'], dict(startLine=7, startColumn=28, endLine=7,
                                                          endColumn=end, startTokenIndex=first, endTokenIndex=last))

    def test_char_overload_with_default(self):
        self.check()

    def test_invalid_assignments(self):
        mismatch = 'type.call-no-match'
        self.check(ENGINE.replace("index, '('", "false, '('"), error=mismatch)
        self.check(ENGINE.replace("index, '(', ')'", 'index'), error=mismatch)
        self.check(quotes=QUOTES.replace('String this', 'Bool this'), error=mismatch)
        self.check(ENGINE.replace('import lib/Quotes', ''), error='semantic.primitive-expression', span=(69, 30, 40))
        self.check(quotes=QUOTES.replace('public find', 'find'), error='semantic.primitive-expression', span=(69, 34, 44))
        self.check(ENGINE.replace('contents.find', 'missing.find'), error='binding.unresolved-reference', span=(35, 34, 35))
        self.check(helper=ZHELPER.replace('index + direction', 'true'), error='assignment')
