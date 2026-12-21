"""Only synthesized data inputs inherit the omitted field storage value."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
BOUNDARY = '''package lib
data class Boundary {
    visible Int length
    visible Bool incomplete
    visible String kind
}
'''
MAIN = '''package probe
import lib/Boundary
class Main {
    public static main() {
        let empty = Boundary()
        let complete = Boundary(7)
        let partial = Boundary(9, true, "quote")
        let a = empty.length
        let b = complete.length
        let c = complete.incomplete
        let d = complete.kind
        let e = partial.incomplete
        let f = partial.kind
        external js { console.log(#{a}, #{b}, #{c}, #{d} === null, #{e}, #{f}); }
    }
}
'''


class DataDefaults(unittest.TestCase):
    def check(self, main, boundary=BOUNDARY, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp, name + '.flat') for name in ('Main', 'Boundary')]
            for path, source in zip(files, (main, boundary)):
                path.write_text(source)
            for index, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{index}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                        self.assertTrue(report['complete'])
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.call-no-match')
                        self.assertEqual(Path(record['source']).resolve(), files[0].resolve())
                        end, first, last = error
                        self.assertEqual(record['range'], dict(startLine=6, startColumn=24, endLine=6,
                                                               endColumn=end, startTokenIndex=first, endTokenIndex=last))
                        self.assertFalse(out.exists())
                    else:
                        self.assertEqual(result.returncode, 0, log[-1000:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         '0 7 false true true quote\n')

    def test_storage_defaults(self):
        self.check(MAIN)

    def test_invalid_inputs(self):
        for args, end, last in [('true', 38, 28), ('7, 1', 38, 30), ('7, true, false', 48, 32),
                                ('7, true, "x", 2', 49, 34)]:
            with self.subTest(args=args):
                self.check(MAIN.replace('Boundary(7)', f'Boundary({args})'), error=(end, 24, last))
        explicit = BOUNDARY.replace('}', '    public construct(this Int length, this Bool incomplete, this String kind) {}\n}')
        self.check(MAIN.replace('Boundary()', 'Boundary(1, false, "x")'), explicit, (35, 29, 33))
