"""Exercise the actual Bound IR segment contract with both source orders."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGES = Path(__file__).resolve().parents[2]
CLI = PACKAGES / 'Flat-Compiler/dist/es6/index.js'
SEGMENT = PACKAGES / 'Flat-Bound-IR/src/flat/bound/BoundInterpolatedStringSegment.flat'
WRITER = PACKAGES / 'Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6AdmittedRuntimeExecution_Test.flat'
MAIN = """package flat/bound
import flat/String
import flat/compiler/models
class Exception { public construct(String message) {} }
class BoundExpression {}
class Literal extends BoundExpression {}
class Main {
    public static main() {
        let range = SourceRange()
        let first = Literal()
        CONTROL
        let parts = [
            BoundInterpolatedStringSegment(range, control, null),
            BoundInterpolatedStringSegment(range, null, first)]
        let text = parts[0].literal()
        let hole = parts[1].literal()
        var Int rejected = 0
        try { BoundInterpolatedStringSegment(range, null, null) }
        catch (Exception error) { rejected++ }
        try { BoundInterpolatedStringSegment(range, control, first) }
        catch (Exception error) { rejected++ }
        external js { console.log(#{text}, #{hole}, #{rejected}); }
    }
}
"""


class SegmentContract(unittest.TestCase):
    def check(self, source=MAIN, span=None):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            control = next(line.strip() for line in WRITER.read_text().splitlines() if ' control = ' in line)
            main.write_text(source.replace('CONTROL', control))
            string = Path(tmp) / 'String.flat'
            string.write_text('package flat\nclass String { public construct(visible native String text) {} }\n')
            model = Path(tmp) / 'SourceRange.flat'
            model.write_text('package flat/compiler/models\nclass SourceRange {}\n')
            for i, order in enumerate(((main, SEGMENT, model, string), (string, model, SEGMENT, main))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'flat/bound/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not span:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         'true false 2\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], 'type.call-no-match')
                    self.assertIn("'BoundInterpolatedStringSegment'", record['message'])
                    r = record['range']
                    self.assertEqual((r['startLine'], r['startColumn'], r['endLine'], r['endColumn']), span)

    def test_alternatives(self):
        self.check()

    def test_wrong_types(self):
        for replacement in ('null, control, null', 'range, first, null', 'range, null, control'):
            self.check(MAIN.replace('range, control, null', replacement), (13, 13, 13, 45 + len(replacement)))


if __name__ == '__main__':
    unittest.main()
