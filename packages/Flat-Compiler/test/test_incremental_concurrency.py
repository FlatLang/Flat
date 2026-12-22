"""Live incremental CLI writers. Set FLATC_JS to an existing compiled CLI."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import unittest


CLI = Path(os.environ.get('FLATC_JS', Path(__file__).resolve().parents[1] / 'dist/es6/index.js')).resolve()

# Only gated writers get this preload. One byte in each direction per boundary;
# neither CLI output buffering nor the speed of compilation controls the race.
GATES = '''
const fs = require('fs'), path = require('path');
const fd = Number(process.env.GATE_FD);
function gate(marker) {
    fs.writeSync(fd, marker);
    const reply = Buffer.alloc(1);
    if (fs.readSync(fd, reply, 0, 1, null) !== 1 || reply.toString() !== '+')
        throw new Error('publication gate closed');
}
if (process.env.GATE_RELEASE === '1') {
    const rmdir = fs.rmdirSync;
    fs.rmdirSync = function(location, ...args) {
        const result = rmdir(location, ...args);
        if (path.resolve(location) === path.resolve('program.js.flat-incremental.json.lock')) gate('R');
        return result;
    };
} else {
    const rename = fs.renameSync;
    fs.renameSync = function(from, to) {
        const dest = path.resolve(to);
        if (dest === path.resolve('program.js')) gate('A');
        if (dest === path.resolve('program.js.flat-incremental.json')) gate('M');
        return rename(from, to);
    };
}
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

    def success(self, result, output, reason, expected, locked=False):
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
        self.assertEqual(sidecar.with_name(sidecar.name + '.lock').exists(), locked)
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

    @contextmanager
    def gated_writer(self, threads, release=False):
        command = self.command(self.out, threads, '--require', self.hook)
        parent, child = socket.socketpair()
        with parent, child, subprocess.Popen(
                command, cwd=self.root, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                pass_fds=(child.fileno(),),
                env=dict(os.environ, GATE_FD=str(child.fileno()), GATE_RELEASE=str(int(release)))) as writer:
            child.close()
            parent.settimeout(30)
            try:
                yield parent, writer
            finally:
                if writer.poll() is None:
                    writer.kill()
                    writer.communicate(timeout=10)

    def finish(self, writer):
        stdout, stderr = writer.communicate(timeout=30)
        return subprocess.CompletedProcess(writer.args, writer.returncode, stdout, stderr)

    def test_initial_death_quarantines_staged_manifest(self):
        self.write_main('A')
        unrelated = self.root / (self.manifest.name + '.tmp-unrelated')
        unrelated.mkdir()
        (unrelated / 'manifest').write_bytes(b'unrelated')
        baseline = set(self.root.iterdir())
        with self.gated_writer(1) as (gate, writer):
            self.assertEqual(gate.recv(1), b'A')
            gate.sendall(b'+')
            self.assertEqual(gate.recv(1), b'M')
            writer.kill()
            self.assertEqual(self.finish(writer).returncode, -signal.SIGKILL)
        self.assertFalse(self.manifest.exists())
        self.assertEqual(self.invoke(self.out, 4).returncode, 1)
        quarantine = self.root / 'quarantined'
        self.lock.rename(quarantine)
        self.assertEqual(set(self.root.iterdir()), baseline | {self.out, quarantine})
        staged, = quarantine.glob('*/manifest')
        payload = staged.read_bytes()
        self.assertEqual(json.loads(payload)['output'], hashlib.sha256(self.out.read_bytes()).hexdigest())
        self.success(self.invoke(self.out, 1), self.out, 'cold', 'A')
        self.success(self.invoke(self.out, 1), self.out, 'exact-hit', 'A')
        self.assertEqual(staged.read_bytes(), payload)
        self.assertEqual((unrelated / 'manifest').read_bytes(), b'unrelated')

    def test_handoff_after_rmdir(self):
        self.write_main('A')
        with self.gated_writer(4, release=True) as (release, first):
            self.assertEqual(release.recv(1), b'R')
            self.assertFalse(self.lock.exists())
            self.write_main('B')
            with self.gated_writer(4) as (publish, second):
                self.assertEqual(publish.recv(1), b'A')
                owner = (self.lock / 'owner.json').read_bytes()
                self.assertEqual(json.loads(owner)['pid'], second.pid)
                release.sendall(b'+')
                self.success(self.finish(first), self.out, 'cold', 'A', locked=True)
                self.assertEqual((self.lock / 'owner.json').read_bytes(), owner)
                publish.sendall(b'+')
                self.assertEqual(publish.recv(1), b'M')
                publish.sendall(b'+')
                self.success(self.finish(second), self.out, 'closure-changed', 'B')
        self.success(self.invoke(self.out, 4), self.out, 'exact-hit', 'B')

    def race(self, threads, other_threads):
        self.write_main('A')
        self.success(self.invoke(self.out, threads), self.out, 'cold', 'A')
        old, prior = self.out.read_bytes(), self.manifest.read_bytes()
        self.write_main('B')
        clean = self.root / 'clean' / self.out.name
        clean.parent.mkdir()
        baseline = set(self.root.iterdir())
        with self.gated_writer(threads) as (parent, writer):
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
            result = self.finish(writer)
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
