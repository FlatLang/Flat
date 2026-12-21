"""Live incremental CLI writers. Set FLATC_JS to an existing compiled CLI."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest


CLI = Path(os.environ.get('FLATC_JS', Path(__file__).resolve().parents[1] / 'dist/es6/index.js')).resolve()

# Only the owner gets this preload. One byte in each direction per boundary;
# neither CLI output buffering nor the speed of compilation controls the race.
GATES = '''
const fs = require('fs'), path = require('path');
const fd = Number(process.env.GATE_FD);
const rename = fs.renameSync;
fs.renameSync = function(from, to) {
    const dest = path.resolve(to);
    if (dest === path.resolve('program.js') ||
        dest === path.resolve('program.js.flat-incremental.json')) {
        fs.writeSync(fd, dest.endsWith('.json') ? 'M' : 'A');
        const reply = Buffer.alloc(1);
        if (fs.readSync(fd, reply, 0, 1, null) !== 1 || reply.toString() !== '+')
            throw new Error('publication gate closed');
    }
    return rename(from, to);
};
'''


@unittest.skipUnless(os.name == 'posix', 'publication gates use inherited descriptors')
class ConcurrentIncrementalPublication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src = self.root / 'src'
        self.src.mkdir()
        (self.src / 'Extra.flat').write_text('package app\nclass Extra {}\n')
        self.out = self.root / 'program.js'
        self.manifest = self.root / 'program.js.flat-incremental.json'
        self.lock = self.root / (self.manifest.name + '.lock')
        self.hook = self.root / 'gates.cjs'
        self.hook.write_text(GATES)

    def write_main(self, value):
        (self.src / 'Main.flat').write_text(
            'package app\nclass Main { public static main() { external js { '
            f"console.log('{value}');" + ' } } }\n')

    def command(self, output, threads, *options):
        return ['node', *options, CLI, self.src, '-target', 'es6', '-threads', str(threads),
                '-main', 'app/Main', '-o', output]

    def invoke(self, output, threads):
        return subprocess.run(self.command(output, threads), cwd=self.root,
                              text=True, capture_output=True, timeout=30)

    def frames(self, result, kind):
        records = (json.loads(line) for line in result.stdout.splitlines() if line.startswith('{'))
        return [r for r in records if r.get('schema') == f'flat.compiler.{kind}.v1']

    def success(self, result, output, reason, expected):
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-1500:])
        state, = self.frames(result, 'incremental')
        batch, = self.frames(result, 'diagnostics')
        self.assertEqual(state['reason'], reason)
        self.assertIs(state['reused'], reason == 'exact-hit')
        self.assertIs(state['manifestPublished'], reason != 'exact-hit')
        self.assertEqual(state['diagnostics'], {'complete': True, 'records': []})
        self.assertTrue(batch['complete'])
        self.assertEqual(batch['records'], state['diagnostics']['records'])
        sidecar = output.with_name(output.name + '.flat-incremental.json')
        self.assertFalse(sidecar.with_name(sidecar.name + '.lock').exists())
        manifest = json.loads(sidecar.read_bytes())
        self.assertEqual('sha256:' + manifest['key'], state['inputFingerprint'])
        self.assertEqual(batch['revision'], state['inputFingerprint'])
        self.assertEqual(manifest['output'], hashlib.sha256(output.read_bytes()).hexdigest())
        self.assertEqual(subprocess.check_output(['node', output], cwd=self.root,
                                                 text=True, timeout=10), expected + '\n')
        return state

    def assert_locked(self, writer, threads, artifact, manifest, owner):
        def snapshot():
            self.assertIsNone(writer.poll())
            self.assertEqual((self.lock / 'owner.json').read_bytes(), owner)
            self.assertEqual(self.out.read_bytes(), artifact)
            self.assertEqual(self.manifest.read_bytes(), manifest)
            return {p: p.stat().st_ino for p in self.root.rglob('*')}

        before = snapshot()
        loser = self.invoke(self.out, threads)
        self.assertEqual(loser.returncode, 1, loser.stderr + loser.stdout[-1500:])
        failure, = self.frames(loser, 'diagnostics')
        self.assertIn(f'Incremental destination is locked: {self.lock}', failure['terminalFailure'])
        self.assertIn('quarantine', failure['terminalFailure'])
        self.assertFalse(self.frames(loser, 'incremental'))
        self.assertFalse(self.frames(loser, 'session'))
        self.assertEqual(snapshot(), before)

    def race(self, threads, other_threads):
        self.write_main('A')
        self.success(self.invoke(self.out, threads), self.out, 'cold', 'A')
        old, prior = self.out.read_bytes(), self.manifest.read_bytes()
        self.write_main('B')
        clean = self.root / 'clean' / self.out.name
        clean.parent.mkdir()
        baseline = set(self.root.iterdir())
        command = self.command(self.out, threads, '--require', self.hook)
        parent, child = socket.socketpair()
        with parent, child, subprocess.Popen(
                command, cwd=self.root, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                pass_fds=(child.fileno(),), env=dict(os.environ, GATE_FD=str(child.fileno()))) as writer:
            child.close()
            parent.settimeout(30)
            try:
                self.assertEqual(parent.recv(1), b'A')
                owner = (self.lock / 'owner.json').read_bytes()
                self.assertEqual(json.loads(owner)['pid'], writer.pid)
                self.assertEqual(json.loads(owner)['destination'], str(self.out))
                self.assert_locked(writer, other_threads, old, prior, owner)
                # An unrelated destination must finish even while this one is locked.
                fresh = self.success(self.invoke(clean, other_threads), clean, 'cold', 'B')
                new = clean.read_bytes()
                self.assertNotEqual(new, old)
                parent.sendall(b'+')
                self.assertEqual(parent.recv(1), b'M')
                self.assert_locked(writer, threads, new, prior, owner)
                parent.sendall(b'+')
                stdout, stderr = writer.communicate(timeout=30)
            finally:
                if writer.poll() is None:
                    writer.kill()
                    writer.communicate(timeout=10)

        result = subprocess.CompletedProcess(command, writer.returncode, stdout, stderr)
        published = self.success(result, self.out, 'closure-changed', 'B')
        self.assertEqual(published['changedSources'], 1)
        self.assertEqual(published['diagnostics'], fresh['diagnostics'])
        self.assertEqual(self.out.read_bytes(), new)
        committed = self.manifest.read_bytes()
        self.assertNotEqual(committed, prior)
        warm = self.success(self.invoke(self.out, threads), self.out, 'exact-hit', 'B')
        self.assertEqual(warm['inputFingerprint'], published['inputFingerprint'])
        self.assertEqual((self.out.read_bytes(), self.manifest.read_bytes()), (new, committed))
        self.assertEqual(set(self.root.iterdir()), baseline)

    def test_serial_owner(self):
        self.race(1, 4)

    def test_parallel_owner(self):
        self.race(4, 1)


if __name__ == '__main__':
    unittest.main()
