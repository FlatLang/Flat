"""Cross-process publication tests. Set FLATC_JS to an existing compiled CLI."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import unittest


CLI = Path(os.environ.get('FLATC_JS', Path(__file__).resolve().parents[1] / 'dist/es6/index.js')).resolve()


class IncrementalPublication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src = self.root / 'src'
        self.src.mkdir()
        self.out = self.root / 'program.js'
        self.manifest = self.root / 'program.js.flat-incremental.json'
        self.write_main('A')

    def write_main(self, value):
        (self.src / 'Main.flat').write_text(
            'package app\nclass Main { public static main() { external js { '
            f"console.log('{value}');" + ' } } }\n')

    def invoke(self, output, *node_options):
        return subprocess.run(['node', *node_options, CLI, self.src, '-target', 'es6',
                               '-main', 'app/Main', '-o', output], cwd=self.root,
                              text=True, capture_output=True, timeout=30)

    def evidence(self, result, schema):
        records = [json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')]
        matches = [record for record in records if record.get('schema') == 'flat.compiler.' + schema + '.v1']
        self.assertEqual(len(matches), 1, result.stdout[-1000:])
        return matches[0]

    def check_build(self, expected, reused=False):
        result = self.invoke(self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        state = self.evidence(result, 'incremental')
        self.assertIs(state['reused'], reused)
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            clean = Path(tmp) / self.out.name
            fresh = self.invoke(clean)
            self.assertEqual(fresh.returncode, 0, fresh.stderr)
            self.assertIs(self.evidence(fresh, 'incremental')['reused'], False)
            self.assertEqual(state['diagnostics'], self.evidence(fresh, 'incremental')['diagnostics'])
            self.assertEqual(self.out.read_bytes(), clean.read_bytes())
        self.assertEqual(subprocess.check_output(['node', self.out], cwd=self.root,
                                                 text=True, timeout=10), expected + '\n')
        return state

    def test_invalid_addition_repair_and_removal(self):
        self.check_build('A')
        prior = self.out.read_bytes(), self.manifest.read_bytes()
        extra = self.src / 'Extra.flat'
        extra.write_text('package app\nclass Extra {')
        failed = self.invoke(self.out)
        clean = self.root / 'clean.js'
        fresh = self.invoke(clean)
        self.assertGreater(failed.returncode, 0)
        self.assertEqual(failed.returncode, fresh.returncode)
        diagnostics = self.evidence(failed, 'diagnostics')['records']
        self.assertEqual(diagnostics, self.evidence(fresh, 'diagnostics')['records'])
        self.assertEqual([d['code'] for d in diagnostics], ['incomplete-type-body'])
        self.assertFalse(clean.exists())
        self.assertEqual((self.out.read_bytes(), self.manifest.read_bytes()), prior)
        extra.write_text('package app\nclass Extra { public static value() -> Int => 42 }')
        self.assertEqual(self.check_build('A')['addedSources'], 1)
        self.assertNotEqual(self.out.read_bytes(), prior[0])
        extra.unlink()
        self.assertEqual(self.check_build('A')['removedSources'], 1)
        self.assertEqual(self.out.read_bytes(), prior[0])
        self.check_build('A', reused=True)

    @unittest.skipUnless(os.name == 'posix', 'requires POSIX signal return codes')
    def test_revert_after_death_between_artifact_and_manifest_renames(self):
        self.check_build('A')
        prior = self.manifest.read_bytes()
        self.write_main('B')
        hook = self.root / 'interrupt.cjs'
        hook.write_text('''
const fs = require('fs'), path = require('path');
const rename = fs.renameSync;
fs.renameSync = function(from, to) {
    if (path.resolve(to) === path.resolve('program.js.flat-incremental.json'))
        process.kill(process.pid, 'SIGKILL');
    return rename(from, to);
};
''')
        interrupted = self.invoke(self.out, '--require', hook)
        self.assertEqual(interrupted.returncode, -signal.SIGKILL, interrupted.stderr)
        self.assertEqual(self.manifest.read_bytes(), prior)
        self.assertEqual(subprocess.check_output(['node', self.out], cwd=self.root,
                                                 text=True, timeout=10), 'B\n')
        # Input now matches the old manifest, but the executable is still B.
        self.write_main('A')
        lock = self.root / (self.manifest.name + '.lock')
        owner = (lock / 'owner.json').read_bytes()
        self.assertGreater(self.invoke(self.out).returncode, 0)
        self.assertEqual((lock / 'owner.json').read_bytes(), owner)
        # Both child processes have exited; quarantine only this fixture's lock.
        lock.rename(self.root / 'quarantined')
        self.assertEqual(self.check_build('A')['reason'], 'output-changed')
        self.check_build('A', reused=True)


# The child writes to real pipes. Release the reader only once JS yields after
# queuing the terminal frame (or exits synchronously, as the old CLI did).
DRAIN_GATE = r'''
const fs = require('fs');
const gate = Number(process.env.GATE_FD);
const write = process.stdout.write.bind(process.stdout);
let signalled = false;
function release() {
    if (!signalled) fs.writeSync(gate, 'R');
    signalled = true;
}
process.stdout.write = function(data, ...args) {
    if (/^\{"schema":"flat\.compiler\.(incremental|diagnostics)\.v1"/.test(String(data))) {
        process.stdout.write = write;
        // Natural exit alone would hang with this unrelated referenced handle.
        setInterval(() => {}, 60000);
        const pad = 'x'.repeat(1024 * 1024) + '\n';
        write(pad);
        process.stderr.write(pad + 'stderr-end\n');
        const result = write(data, ...args);
        process.once('exit', release);
        setImmediate(release);
        return result;
    }
    return write(data, ...args);
};
'''


@unittest.skipUnless(os.name == 'posix', 'delayed readers use inherited descriptors')
class CliDrain(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / 'Main.flat'
        self.source.write_text('package app\nclass Main { public static main() {} }')
        self.manifest = self.root / 'program.js.flat-incremental.json'
        self.hook = self.root / 'gate.cjs'
        self.hook.write_text(DRAIN_GATE)

    def invoke(self, status, closed=None):
        reader, writer = socket.socketpair()
        with reader, writer:
            reader.settimeout(60)
            args = ['node', '--require', self.hook, CLI, self.source, '-target', 'es6',
                    '-main', 'app/Main', '-o', 'program.js']
            with subprocess.Popen(args, cwd=self.root, pass_fds=(writer.fileno(),),
                                  env=dict(os.environ, GATE_FD=str(writer.fileno())),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                writer.close()
                try:
                    self.assertEqual(reader.recv(1), b'R')
                    if closed:
                        getattr(child, closed).close()
                    stdout, stderr = child.communicate(timeout=60)
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait()
        self.assertEqual(child.returncode, status, (stderr or b'')[-500:])
        self.assertFalse(Path(str(self.manifest) + '.lock').exists())
        pad = b'x' * (1024 * 1024) + b'\n'
        if closed != 'stderr':
            self.assertTrue(stderr == pad + b'stderr-end\n', len(stderr))
        if closed != 'stdout':
            self.assertEqual(stdout.count(pad), 1)
            return [json.loads(line) for line in stdout.splitlines() if line.startswith(b'{')]

    def test_cold_then_warm(self):
        self.manifest.write_text('{corrupt-state')
        for warm in (False, True):
            frames = self.invoke(0)
            state, = [f for f in frames if f['schema'] == 'flat.compiler.incremental.v1']
            self.assertEqual(state['reason'], 'exact-hit' if warm else 'cold')
            self.assertIs(state['reused'], warm)
            self.assertIs(state['manifestPublished'], not warm)
            self.assertEqual(frames[-2], state)
            expected = dict(schema='flat.compiler.diagnostics.v1', revision=state['inputFingerprint'],
                            complete=True, records=[])
            if not warm:
                expected.update(diagnosticCount=0, cancelled=False, cleanupSettled=True, terminalFailure=None)
            self.assertEqual([f for f in frames if f['schema'] == expected['schema']], [expected])
            self.assertEqual(frames[-1], expected)
            self.assertEqual(set(self.root.iterdir()), {self.source, self.hook, self.manifest, self.root / 'program.js'})

    def test_failed_compile(self):
        self.source.write_text('class Main { public static main( {')
        frames = self.invoke(1)
        admission, = [f for f in frames if f['schema'] == 'flat.compiler.invocation-admission.v1']
        batch, = [f for f in frames if f['schema'] == 'flat.compiler.diagnostics.v1']
        self.assertEqual(frames[-1], batch)
        self.assertFalse(any(f['schema'] == 'flat.compiler.incremental.v1' for f in frames))
        message = 'Flat source ended inside an incomplete top-level type body'
        self.assertEqual(batch, dict(schema='flat.compiler.diagnostics.v1', revision=admission['revision'],
            complete=True, diagnosticCount=1, cancelled=False, cleanupSettled=True,
            terminalFailure="Failed to compile package 'program.js': " + message,
            records=[dict(code='incomplete-type-body', message=message, source=str(self.source),
                          range=dict(startLine=1, startColumn=12, endLine=1, endColumn=35,
                                     startTokenIndex=2, endTokenIndex=8))]))
        self.assertEqual(set(self.root.iterdir()), {self.source, self.hook})

    def test_closed_reader_does_not_strand_other_stream(self):
        for stream in ('stdout', 'stderr'):
            with self.subTest(stream=stream):
                self.invoke(1, closed=stream)


if __name__ == '__main__':
    unittest.main()
