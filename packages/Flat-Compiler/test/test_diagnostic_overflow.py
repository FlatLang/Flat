"""An oversized owner failure must not prevent terminal CLI reporting."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'


class DiagnosticOverflow(unittest.TestCase):
    def test_untyped_and_ranged_overflow(self):
        missing = 'Missing' + 'x' * 5000
        for case, source, entry in [
            ('entry', 'class Power { public static main() {} }', missing),
            ('base', f'class Power extends {missing} {{ public static main() {{}} }}', 'Power'),
        ]:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                path, output = root / 'Power.flat', root / 'result.js'
                path.write_text(source)
                observed = []
                for _ in range(2):
                    result = subprocess.run(['node', CLI, path, '-target', 'es6', '-main', entry, '-o', output],
                                            cwd=root, text=True, capture_output=True, timeout=60)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(set(root.iterdir()), {path})
                    log = result.stdout + result.stderr
                    self.assertNotIn(missing, log)
                    frames = [json.loads(line) for line in log.splitlines() if line.startswith('{')]
                    admission, = [f for f in frames if f['schema'] == 'flat.compiler.invocation-admission.v1']
                    session, = [f for f in frames if f['schema'] == 'flat.compiler.session.v1']
                    batch, = [f for f in frames if f['schema'] == 'flat.compiler.diagnostics.v1']
                    self.assertEqual(batch['revision'], admission['revision'])
                    self.assertEqual(session['artifactCount'], 0)
                    self.assertFalse(session['diagnostics']['complete'])
                    self.assertFalse(batch['complete'])
                    self.assertEqual(batch['records'], [])
                    for frame in (session, batch):
                        self.assertEqual(frame['diagnosticCount'], 1)
                        self.assertTrue(frame['cleanupSettled'])
                        self.assertFalse(frame['cancelled'])
                    self.assertIn('truncated', batch['terminalFailure'])
                    self.assertIn('Missing', batch['terminalFailure'])
                    self.assertLess(len(batch['terminalFailure']), 4096)
                    if case == 'base':
                        self.assertIn('Power.flat', batch['terminalFailure'])
                    observed.append(batch)
                self.assertEqual(*observed)
