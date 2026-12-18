"""Exercise lexical continue targets through the public compiler and Node."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'


class ForeachCleanup(unittest.TestCase):
    def probe(self, body, expected=None):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            out = Path(tmp) / 'main.js'
            src.write_text('package app\nclass Main { public static main() {\n' + body + '\n} }')
            result = subprocess.run(['node', COMPILER, src, '-target', 'es6', '-main', 'app/Main',
                                     '-o', out], cwd=tmp, capture_output=True, text=True, timeout=45)
            log = result.stdout + result.stderr
            if expected is not None:
                self.assertEqual(result.returncode, 0, log[-1000:])
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)
                return
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(out.exists())
            diagnostic = next(json.loads(line) for line in log.splitlines()
                              if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
            record, = diagnostic['records']
            self.assertEqual(record['code'], 'semantic.continue-outside-loop')
            column = body.rindex('continue') + 1
            span = record['range']
            self.assertEqual((span['startLine'], span['startColumn'], span['endColumn']),
                             (3, column, column + 8))

    def test_nested_cleanup(self):
        self.probe('''for (i in 0..4) {
    try {
        for (j in 0..2) {
            try { if (j == 0) { continue; } }
            finally { external js { console.log(#{i}, #{j}); } }
            external js { console.log('inner'); }
        }
        if (i == 0) { continue; }
        if (i == 1) { throw "stop"; }
    } catch (String error) {
        external js { console.log('caught'); }
        continue;
    } finally {
        external js { console.log('cleanup', #{i}); }
        if (i == 2) { continue; }
    }
    external js { console.log('tail'); }
}''', '0 0\n0 1\ninner\ncleanup 0\n1 0\n1 1\ninner\ncaught\ncleanup 1\n'
      '2 0\n2 1\ninner\ncleanup 2\n3 0\n3 1\ninner\ncleanup 3\ntail\n')

    def test_unowned_continue(self):
        for body in ['try { for (i in 0..2) { continue; } } finally { continue; }',
                     'try { continue; } finally { let done = 1; }',
                     'try { throw "error"; } catch (String error) { continue; }']:
            with self.subTest(body=body):
                self.probe(body)
