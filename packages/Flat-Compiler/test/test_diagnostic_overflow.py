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

    def test_oversized_recompile_preserves_last_success(self):
        valid = "class Power { public static main() { external js { console.log('ok'); } } }"
        missing = 'Missing' + 'x' * 5000
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, output = root / 'Power.flat', root / 'result.js'
            manifest = root / 'result.js.flat-incremental.json'

            def invoke(expected_exit):
                result = subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'Power', '-o', output],
                                        cwd=root, text=True, capture_output=True, timeout=60)
                log = result.stdout + result.stderr
                self.assertEqual(result.returncode, expected_exit, log)
                return [json.loads(line) for line in log.splitlines() if line.startswith('{')]

            path.write_text(valid)
            invoke(0)
            prior = output.read_bytes(), manifest.read_bytes()
            path.write_text(valid.replace('Power', f'Power extends {missing}'))
            for _ in range(2):
                frames = invoke(1)
                batch, = [f for f in frames if f['schema'] == 'flat.compiler.diagnostics.v1']
                self.assertFalse(batch['complete'])
                self.assertIn('truncated', batch['terminalFailure'])
                session, = [f for f in frames if f['schema'] == 'flat.compiler.session.v1']
                self.assertEqual(session['artifactCount'], 0)
                self.assertFalse(any(f['reused'] for f in frames
                                     if f['schema'] == 'flat.compiler.incremental.v1'))
                self.assertEqual((output.read_bytes(), manifest.read_bytes()), prior)

            path.write_text(valid)
            state, = [f for f in invoke(0) if f['schema'] == 'flat.compiler.incremental.v1']
            self.assertIs(state['reused'], True)
            self.assertEqual(state['reason'], 'exact-hit')
            self.assertEqual((output.read_bytes(), manifest.read_bytes()), prior)
            self.assertEqual(subprocess.check_output(['node', output], cwd=root, text=True, timeout=10), 'ok\n')
