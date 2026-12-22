"""Receiver-qualified properties and same-name methods have distinct call shapes."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TOOLS = '''package lib
extension class Tools {
    public Bool String.ready => this == "go"
    public ready(String this) -> Bool { return false; }
}
'''
MAIN = '''package app
import lib/Tools
class Main {
    public static read(String input) -> Bool { return input.ready; }
    public static main() {
        let result = read("go")
        let value = "go"
        let other = value.ready()
        external { console.log(#{result}, #{other}); }
    }
}
'''


class ExtensionProperty(unittest.TestCase):
    def check(self, client=MAIN, owner=TOOLS, error=None, span=None, matcher=None, owner_error=False, line=4):
        with tempfile.TemporaryDirectory() as tmp:
            main, tools = Path(tmp, 'Main.flat'), Path(tmp, 'Tools.flat')
            main.write_text(client)
            tools.write_text(owner)
            files = [main, tools]
            if matcher:
                files.append(Path(tmp, 'Matchers.flat'))
                files[-1].write_text(matcher)
            for i, order in enumerate((files, files[::-1])):
                out = Path(tmp, f'{i}.js')
                result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'app/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = result.stdout + result.stderr
                if error is None:
                    self.assertEqual(result.returncode, 0, log[-800:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true false\n')
                    continue
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out.exists())
                report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                self.assertTrue(report['complete'])
                record, = report['records']
                self.assertEqual(record['code'], error)
                self.assertEqual(Path(record['source']).resolve(), (tools if matcher or owner_error else main).resolve())
                start, end, first, last = span
                self.assertEqual(record['range'], dict(startLine=line, endLine=line, startColumn=start,
                                                       endColumn=end, startTokenIndex=first, endTokenIndex=last))

    def test_property_and_call(self):
        self.check()

    def test_sibling_defaults(self):
        owner = '''package lib
extension class Tools {
    public Bool String.ready => check()
    public check(String this, Int start = 0, Int step = 1) -> Bool { return this == "go" && step == 1; }
    public ready(String this) -> Bool { return check(step: 2); }
}
'''
        self.check(owner=owner)
        self.check(owner=owner.replace('check()', 'check(false)'), owner_error=True, line=3,
                   error='type.call-no-match', span=(33, 45, 12, 16))
        self.check(owner=owner.replace('step: 2', 'step: false'), owner_error=True, line=5,
                   error='type.call-no-match', span=(60, 65, 58, 59))

    def test_imported_implicit_call(self):
        matcher = '''package lib
extension class Matchers { public matches(String this, Int n) -> Bool { return this == "go" && n == 1; } }
'''
        owner = TOOLS.replace('extension class', 'import lib/Matchers\nextension class').replace('this == "go"', 'matches(1)')
        self.check(owner=owner, matcher=matcher)
        self.check(owner=owner.replace('matches(1)', 'matches(false)'), matcher=matcher,
                   error='type.call-no-match', span=(33, 47, 16, 20))

    def test_visibility_and_type(self):
        self.check(owner=TOOLS.replace('public Bool', 'private Bool'),
                   error='binding.unresolved-member', span=(55, 66, 20, 23))
        self.check(client=MAIN.replace('import lib/Tools', ''),
                   error='binding.unresolved-member', span=(55, 66, 16, 19))
        self.check(client=MAIN.replace('String input', 'Int input').replace('read("go")', 'read(5)'),
                   error='type.call-no-match', span=(52, 57, 20, 21))
