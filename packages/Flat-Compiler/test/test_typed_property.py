"""Compile visible typed setters in both declaration orders."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MODEL = '''package probe
class Item { public construct(visible Int id) {} }
class Box {
    var Item? stored
    visible Item? item {
        get { external { console.log("get"); } return stored }
        set(Item next) { external { console.log("set"); } stored = next }
    }
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let b = Box()
        BODY
    }
}
'''


class TypedProperty(unittest.TestCase):
    def check(self, body, model=MODEL, error=None, span=None):
        for reverse in (False, True):
            with self.subTest(body=body, model=model, reverse=reverse), tempfile.TemporaryDirectory() as tmp:
                main, box, out = (Path(tmp, name) for name in ('Main.flat', 'Box.flat', 'out.js'))
                main.write_text(MAIN.replace('BODY', body))
                box.write_text(model)
                files = [box, main] if reverse else [main, box]
                run = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                     cwd=tmp, text=True, capture_output=True, timeout=90)
                log = run.stdout + run.stderr
                if not error:
                    self.assertEqual(run.returncode, 0, log[-700:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                     'get\nset\nget\ntrue true\n')
                    continue
                self.assertEqual(run.returncode, 1, log[-700:])
                self.assertFalse(list(Path(tmp).glob('out.js*')))
                report = next(json.loads(row) for row in log.splitlines() if 'diagnostics.v1' in row)
                self.assertTrue(report['cleanupSettled'] and report['complete'], report)
                record, = report['records']
                self.assertEqual(record['code'], error)
                line, start, end, first, last = span
                self.assertEqual(Path(record['source']).resolve(), (main if line == 5 else box).resolve())
                self.assertEqual(record['range'], dict(startLine=line, startColumn=start, endLine=line,
                                                       endColumn=end, startTokenIndex=first, endTokenIndex=last))

    def test_independent_types(self):
        self.check('let a = b.item; let x = Item(7); b.item = x; let c = b.item; '
                   'external { console.log(#{a} === null, #{c} === #{x}); }',
                   MODEL.replace('stored\n', 'stored = null\n'))
        self.check('let Item x = b.item', error='binding.local-initializer-type', span=(5, 9, 28, 17, 24))
        self.check('let x = b.item.id', error='binding.unresolved-member', span=(5, 17, 26, 20, 25))
        self.check('b.item = null', error='type.call-no-match', span=(5, 9, 22, 17, 22))
        self.check('b.item = Box()', error='type.call-no-match', span=(5, 9, 23, 17, 24))

    def test_headers(self):
        setter = MODEL.splitlines()[6].strip()
        for header, span in [('set() {}', (7, 9, 16, 36, 40)), ('set(Item) {}', (7, 9, 20, 36, 41)),
                             ('set(Item a, Item b) {}', (7, 9, 30, 36, 45))]:
            self.check('', MODEL.replace(setter, header), 'invalid-braced-member', span)
        for header, span in [('set {}', (7, 13, 14, 37, 38)), ('get {}', (7, 9, 12, 36, 37)),
                             ('set(Item a) {} set(Item b) {}', (7, 24, 27, 43, 44))]:
            self.check('', MODEL.replace(setter, header), 'invalid-class-syntax', span)
        for modifier in ('visible lazy', 'visible static'):
            self.check('', MODEL.replace('visible Item?', modifier + ' Item?'),
                       'invalid-class-syntax', (7, 9, 12, 37, 38))
        self.check('', MODEL.replace('visible Item?', 'var Item?'), 'invalid-class-syntax', (7, 12, 13, 37, 38))


if __name__ == '__main__':
    unittest.main()
