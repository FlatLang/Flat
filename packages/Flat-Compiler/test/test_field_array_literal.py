"""Stored field destinations supply context without changing literal evaluation."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
FIXTURE = PACKAGE / 'test-fixtures/field-array-literal'
CLI = PACKAGE / 'dist/es6/index.js'


class FieldArrayLiteral(unittest.TestCase):
    def check(self, assignment, expected=None, bad=None, static=False):
        source = (FIXTURE / 'Main.flat').read_text().replace('values = [item]', assignment)
        if static:
            source = source.replace('visible String[] values', 'static String[] values')
            source = source.replace('owner.values', 'Main.values')
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            main.write_text(source)
            array = FIXTURE / 'Array.flat'
            for i, inputs in enumerate(((array, main), (main, array))):
                with self.subTest(first=inputs[0].name, assignment=assignment):
                    out = Path(tmp) / f'program{i}.js'
                    result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=45)
                    log = result.stdout + result.stderr
                    if not bad:
                        self.assertEqual(result.returncode, 0, log[-800:])
                        self.assertEqual(subprocess.check_output(['node', out], cwd=tmp,
                                         text=True, timeout=10), expected)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines()
                                  if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], 'type.array-element-conversion')
                    span = record['range']
                    start = source.splitlines()[6].index(bad) + 1
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (7, start, 7, start + len(bad)))
                    self.assertEqual(span['endTokenIndex'], span['startTokenIndex'] + 1)

    def test_replaces_collection(self):
        self.check('values = [item]', 'true 1\n')
        self.check('this.values = [item, item]', 'true 2\n')

    def test_static_field(self):
        self.check('values = [item]', 'true 1\n', static=True)
        self.check('values = [item, false]', bad='false', static=True)

    def test_wrong_element(self):
        self.check('values = [false]', bad='false')
        self.check('this.values = [42]', bad='42')
