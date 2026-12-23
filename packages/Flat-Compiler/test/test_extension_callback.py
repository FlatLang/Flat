"""Only inapplicable ordinary callback calls may fall back to imported extensions."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package app
import lib/Text
import lib/Tools
class Main {
    public static main() {
        let text = Text()
        let result = text.split({ _ == 1 })
        external js { console.log(#{result}); }
    }
}
'''
TEXT = 'package lib\nclass Text { public split(Int n) -> Bool { return false; } }'
TOOLS = '''package lib
extension class Tools {
    public split(Text this, check(Int x) -> Bool) -> Bool { return check(1); }
}
'''


class ExtensionCallback(unittest.TestCase):
    def check(self, main=MAIN, text=TEXT, tools=TOOLS, *, expected='true\n', error=None, token=28):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp, name + '.flat') for name in ('Main', 'Text', 'Tools')]
            for path, source in zip(files, (main, text, tools)):
                path.write_text(source)
            for i, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{i}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'app/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-1000:])
                        self.assertEqual(subprocess.check_output(['node', '--unhandled-rejections=strict', out],
                                                                 cwd=tmp, text=True, timeout=10), expected)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(Path(record['source']).resolve(), files[0].resolve())
                    self.assertEqual(record['code'], error)
                    self.assertEqual(record['range'], dict(startLine=7, startColumn=22, endLine=7,
                                                           endColumn=44, startTokenIndex=token, endTokenIndex=token + 10))

    def test_fallback(self):
        self.check()
        self.check(text=TEXT.replace('Int n', 'check(Bool x) -> Bool'))
        self.check(text='package lib\nclass Text {}')

    def test_ordinary_priority(self):
        ordinary = TEXT.replace('Int n', 'check(Int x) -> Bool')
        self.check(text=ordinary, expected='false\n')
        ambiguous = ordinary[:-1] + ' public split(check(Long x) -> Bool) -> Bool { return true; } }'
        self.check(text=ambiguous, error='type.call-ambiguous')

    def test_invalid_extensions(self):
        self.check(main=MAIN.replace('import lib/Tools', ''), error='type.call-no-match', token=24)
        for invalid in (TOOLS.replace('public ', ''), TOOLS.replace('Text this', 'Int this'),
                        TOOLS.replace('check(Int x)', 'check(Bool x)').replace('check(1)', 'check(true)')):
            with self.subTest(tools=invalid):
                self.check(tools=invalid, error='type.call-no-match')
