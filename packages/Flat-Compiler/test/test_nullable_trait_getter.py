"""A preceding default must not consume the next nullable getter header."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_inherited_property import CLI

CURSOR = '''package probe
trait<E> {
    visible Bool ready => false
    visible E? current => null
}
'''
EMPTY = 'package probe\nclass Empty implements Cursor<Int> {}\n'
FULL = '''package probe
class Full implements Cursor<Int> {
    override visible Int? current => 0
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let Cursor<Int> a = Empty()
        let Cursor<Int> b = Full()
        let Int? missing = a.current
        let Int? present = b.current
        external js { console.log(#{missing} === null, #{present} === 0); }
    }
}
'''


class NullableTraitGetter(unittest.TestCase):
    def check(self, cursor=CURSOR, empty=EMPTY, full=FULL, main=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            files = []
            for name, text in [('Cursor', cursor), ('Empty', empty), ('Full', full), ('Main', main)]:
                path = root / (name + '.flat')
                path.write_text(text)
                files.append(path)
            for order in (files, files[::-1]):
                with self.subTest(first=order[0].name):
                    out = order[0].with_suffix('.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=root, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        run = subprocess.run(['node', out], cwd=root, text=True, capture_output=True, timeout=10)
                        self.assertEqual((run.returncode, run.stdout, run.stderr), (0, 'true true\n', ''))
                        continue
                    self.assertEqual(result.returncode, 1, log[-900:])
                    self.assertFalse(out.exists())
                    report, = (json.loads(line) for line in log.splitlines()
                               if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'])
                    self.assertIs(report['cleanupSettled'], True)
                    self.assertIs(report['cancelled'], False)
                    self.assertEqual(report['diagnosticCount'], 1)
                    record, = report['records']
                    source, code, message, span = error
                    self.assertEqual(record['source'], str(root / source))
                    self.assertEqual(record['code'], code)
                    self.assertEqual(record['message'], message.format(source=root / source))
                    keys = ('startLine', 'startColumn', 'endLine', 'endColumn', 'startTokenIndex', 'endTokenIndex')
                    self.assertEqual(tuple(record['range'][key] for key in keys), span)

    def test_default_and_abstract(self):
        self.check()
        self.check(cursor=CURSOR.replace(' => null', ''),
                   empty=EMPTY.replace('{}', '{ override visible Int? current => null }'))

    def test_required_observation(self):
        self.check(main=MAIN.replace('Int? missing', 'Int missing'), error=(
            'Main.flat', 'binding.local-initializer-type',
            "Local initializer type mismatch for 'missing' at {source}@compiler-input:31..38: "
            'nullable:primitive:Int -> primitive:Int', (6, 9, 6, 36, 31, 38)))

    def test_wrong_element(self):
        self.check(full=FULL.replace('Int? current => 0', 'Bool? current => false'), error=(
            'Full.flat', 'type.interface-result', "Invalid interface result for 'current'", (3, 5, 3, 44, 10, 17)))

    def test_required_step_cannot_be_nullable(self):
        self.check(cursor=CURSOR.replace('visible Bool ready => false', 'visible E step'),
                   empty=EMPTY.replace('{}', '{ override visible Int step => 1 }'),
                   full=FULL.replace('    override', '    override visible Int? step => null\n    override'),
                   error=('Full.flat', 'type.interface-result', "Invalid interface result for 'step'",
                          (3, 5, 3, 39, 10, 17)))
