"""Offline CLI tests. Set FLAT_LOCAL_WORKSPACE to exercise existing dist files too."""
import hashlib
import json
import os
import select
import signal
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().with_name('offline_toolchain.py')


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='flat recovery ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / 'private install'
        (self.home / 'node').symlink_to(shutil.which('node'))
        self.env = dict(PATH=tmp.name, HOME=tmp.name, TMPDIR=tmp.name,
                        FLAT_HOME=str(self.home / 'flat'))
        pair = self.home / 'pair'
        pair.mkdir()
        self.airship = pair / 'airship.js'
        self.compiler = pair / 'index.js'
        # State-machine double only. The local_dist test uses unmodified real tools.
        self.airship.write_text(r"""
if (process.argv.includes('--hold')) {
    const fs = require('fs');
    fs.writeSync(1, 'R');
    if (fs.readSync(0, Buffer.alloc(1), 0, 1) !== 1) throw Error('gate closed');
}
console.log("A");
require(process.argv[process.argv.indexOf("--flatc-script") + 1]);
if (process.argv.includes('install')) {
    const fs = require('fs'), root = 'packages/Flat-Core/';
    const src = fs.readFileSync(root + 'src/app/Main.flat', 'utf8');
    fs.mkdirSync(root + 'dist/es6', {recursive: true});
    fs.writeFileSync(root + 'dist/es6/probe.js', src.match(/console\.log\('[a-f0-9]+'\);/)[0]);
}
""")
        self.compiler.write_text('console.log("1")')

    def cli(self, *args, success=True):
        result = subprocess.run([sys.executable, '-I', SCRIPT, self.root, *args],
                                env=self.env, cwd=self.home, text=True,
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode == 0, success, result.stderr + result.stdout)
        return result.stdout.strip()

    def pin(self):
        return hashlib.sha256(b''.join(hashlib.sha256(p.read_bytes()).digest()
                                       for p in (self.airship, self.compiler))).hexdigest()

    def install(self, success=True):
        return Path(self.cli('install', self.pin(), self.airship, self.compiler, success=success))

    def test_probe_timeout_allows_airship_to_settle_its_compiler(self):
        self.check_probe_cleanup('timeout', b'timed out')

    def test_probe_cancellation_allows_airship_to_settle_its_compiler(self):
        self.check_probe_cleanup('cancel', b'interrupted by signal')

    def check_probe_cleanup(self, mode, message):
        # Airship owns the compiler's separate group. Only Airship may signal it.
        ready = self.home / 'ready'
        os.mkfifo(ready)
        settled = self.home / 'settled'
        self.compiler.write_text(f'''
const fs = require('fs');
process.on('SIGTERM', () => process.exit(0));
setTimeout(() => process.exit(2), 10000);
fs.writeFileSync({json.dumps(str(ready))}, 'R');
''')
        self.airship.write_text(f'''
const child = require('child_process').spawn(process.execPath,
    [process.argv[process.argv.indexOf('--flatc-script') + 1]],
    {{ detached: true, stdio: 'ignore' }});
process.on('SIGTERM', () => {{
    child.once('close', code => {{
        if (code === 0) require('fs').writeFileSync({json.dumps(str(settled))}, 'done');
        process.exit(1);
    }});
    child.kill('SIGTERM');
}});
''')
        # Expire the real CLI's wait only once the compiler has installed its handler.
        gate = r'''
import os, runpy, select, signal, subprocess, sys
mode = sys.argv.pop(1)
fd = os.open(sys.argv.pop(1), os.O_RDWR | os.O_NONBLOCK)
wait = subprocess.Popen.wait
def expire(process, timeout=None):
    if timeout is not None and timeout > 15:
        subprocess.Popen.wait = wait
        assert select.select([fd], [], [], 10)[0] and os.read(fd, 1) == b'R'
        if mode == 'cancel':
            os.kill(os.getpid(), signal.SIGTERM)
        raise subprocess.TimeoutExpired(process.args, timeout)
    return wait(process, timeout)
subprocess.Popen.wait = expire
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
'''
        result = subprocess.run([sys.executable, '-I', '-c', gate, mode, ready, SCRIPT, self.root,
                                 'install', self.pin(), self.airship, self.compiler],
                                cwd=self.home, env=self.env, capture_output=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertFalse((self.root / 'releases.json').exists())
        self.assertTrue(settled.exists(), 'Airship killed before compiler cleanup')

    def test_pin_required_before_execution(self):
        marker = self.home / 'executed'
        self.compiler.write_text(f"require('fs').writeFileSync({str(marker)!r}, 'x')")
        for args in ((), ('bad',), ('0' * 64,)):
            self.cli('install', *args, self.airship, self.compiler, success=False)
            self.assertFalse(marker.exists())
            self.assertFalse((self.root / 'releases.json').exists())
        self.install()
        self.assertTrue(marker.exists())

    def test_pin_checks_exact_entries(self):
        extra = self.compiler.parent / 'package.json'
        extra.write_text('{}')
        self.install(success=False)
        extra.unlink()
        self.compiler.write_text("require('fs').mkdirSync(__dirname + '/extra')")
        self.install(success=False)
        self.compiler.write_text('console.log("1")')
        first = self.install()
        (first / '.hidden').touch()
        self.cli('flatc', success=False)
        self.install(success=False)
        self.cli('repair', first.name, self.airship, self.compiler)
        self.assertFalse((first / '.hidden').exists())

    def test_pin_reinstalls_damaged_inactive_pair_after_rollback(self):
        first = self.install()
        self.compiler.write_text('console.log("2")')
        pin = self.pin()
        second = self.install()
        (second / 'index.js').unlink()
        self.assertEqual(Path(self.cli('rollback')), first)
        self.cli('install', first.name, self.airship, self.compiler, success=False)
        self.assertEqual(self.cli('flatc'), '1')
        self.assertFalse((second / 'index.js').exists())
        self.assertEqual(Path(self.cli('install', pin, self.airship, self.compiler)), second)
        self.assertEqual(self.cli('flatc'), '2')
        self.assertEqual(Path(self.cli('rollback')), first)
        self.assertEqual(self.cli('flatc'), '1')

    def generated(self):
        packages = self.home / 'packages'
        airship = packages / 'Airship/dist/airship.js'
        compiler = packages / 'Flat-Compiler/dist/es6/index.js'
        for source, target in ((self.airship, airship), (self.compiler, compiler)):
            target.parent.mkdir(parents=True)
            shutil.copyfile(source, target)
        return airship, compiler

    def test_package_matches_install_and_repair(self):
        sources = self.generated()
        pin = hashlib.sha256(b''.join(hashlib.sha256(p.read_bytes()).digest()
                                      for p in sources)).hexdigest()
        self.assertEqual(self.cli('package', self.home), pin)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['airship.js', 'index.js'])
        for source in sources:
            self.assertEqual((self.root / source.name).read_bytes(), source.read_bytes())
            source.unlink()
        self.airship, self.compiler = self.root / 'airship.js', self.root / 'index.js'
        self.root = self.home / 'consumer'
        installed = self.install()
        self.assertEqual(installed.name, pin)
        (installed / 'index.js').unlink()
        self.cli('repair', pin, self.airship, self.compiler)
        self.assertEqual(self.cli('airship'), 'A\n1')

    def test_package_rejects_invalid_input_without_output_or_clobber(self):
        _, compiler = self.generated()
        for script in ('', 'process.exit(0)', "require('fs').appendFileSync(__filename, ' ')",
                       "require('fs').writeFileSync(__dirname + '/extra', 'x')"):
            compiler.write_text(script)
            self.cli('package', self.home, success=False)
            self.assertFalse(self.root.exists())
        compiler.unlink()
        self.cli('package', self.home, success=False)
        compiler.symlink_to(self.compiler)
        self.cli('package', self.home, success=False)
        self.assertFalse(self.root.exists())
        compiler.unlink()
        shutil.copyfile(self.compiler, compiler)
        self.root.mkdir()
        self.cli('package', self.home, success=False)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_recover_pair_even_when_active_compiler_is_missing(self):
        first = self.install()
        self.assertEqual(self.cli('airship'), 'A\n1')
        self.airship.write_text(self.airship.read_text().replace('"A"', '"B"'))
        self.compiler.write_text('console.log("2")')
        second = self.install()
        self.assertEqual(self.cli('airship'), 'B\n2')
        (second / 'index.js').unlink()
        self.cli('airship', success=False)
        self.assertEqual(Path(self.cli('rollback')), first)
        self.assertEqual(self.cli('airship'), 'A\n1')

    def test_bad_upgrade_and_duplicate_do_not_displace_backup(self):
        self.install()
        self.cli('rollback', success=False)
        self.compiler.write_text('console.log("2")')
        self.install()
        self.install()
        self.compiler.write_text('function (')
        self.install(success=False)
        self.assertEqual(self.cli('flatc'), '2')
        self.cli('rollback')
        self.assertEqual(self.cli('flatc'), '1')

    def test_upgrade_cannot_replace_good_backup_with_broken_active(self):
        self.install()
        self.compiler.write_text('console.log("2")')
        second = self.install()
        (second / 'index.js').unlink()
        self.compiler.write_text('console.log("3")')
        self.install(success=False)
        self.cli('rollback')
        self.assertEqual(self.cli('flatc'), '1')

    def test_upgrade_preserves_backup_when_current_pin_is_null(self):
        first = self.install()
        self.compiler.write_text('console.log("2")')
        self.install()
        state = self.root / 'releases.json'
        damaged = f'[null, "{first.name}"]'
        state.write_text(damaged)
        self.compiler.write_text('console.log("3")')
        self.install(success=False)
        self.assertEqual(state.read_text(), damaged)
        self.assertEqual(Path(self.cli('rollback')), first)
        self.assertEqual(self.cli('flatc'), '1')

    def test_modified_backup_not_activated(self):
        first = self.install()
        self.compiler.write_text('console.log("2")')
        self.install()
        (first / 'index.js').write_text('console.log("changed")')
        self.cli('rollback', success=False)
        self.assertEqual(self.cli('flatc'), '2')
        self.cli('airship', '--flatc-runtime', 'java', success=False)

    def test_repair_only_exact_pinned_sole_selection(self):
        first = self.install()
        (first / 'index.js').unlink()
        self.install(success=False)
        self.cli('repair', '0' * 64, self.airship, self.compiler, success=False)
        self.compiler.write_text('console.log("2")')
        self.cli('repair', first.name, self.airship, self.compiler, success=False)
        self.assertFalse((first / 'index.js').exists())
        self.compiler.write_text('console.log("1")')
        self.cli('repair', first.name, self.airship, self.compiler)
        self.assertEqual(self.cli('airship'), 'A\n1')
        self.compiler.write_text('console.log("2")')
        second = self.install()
        (second / 'index.js').unlink()
        self.cli('repair', second.name, self.airship, self.compiler, success=False)
        self.cli('rollback')
        self.assertEqual(self.cli('flatc'), '1')

    def interrupt(self, phase, *args):
        # Stop the actual CLI on either side of its atomic rename, without sleeps
        # or a production fault-injection switch.
        gate = r"""
import pathlib, runpy, sys
phase = sys.argv.pop(1)
sys.argv.pop(0)
repair = sys.argv[2] == 'repair'
replace = pathlib.Path.rename if repair else pathlib.Path.replace
def pause():
    print('ready', flush=True)
    input()
def gated(path, target):
    if (path.name != 'candidate' if repair else target.name != 'releases.json'):
        return replace(path, target)
    if phase == 'before':
        pause()
    result = replace(path, target)
    if phase == 'after':
        pause()
    return result
if repair:
    pathlib.Path.rename = gated
else:
    pathlib.Path.replace = gated
runpy.run_path(sys.argv[0], run_name='__main__')
"""
        cmd = [sys.executable, '-I', '-c', gate, phase, SCRIPT, self.root, *args]
        with subprocess.Popen(cmd, cwd=self.home, env=self.env, text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
            try:
                self.assertTrue(select.select([process.stdout], [], [], 30)[0])
                self.assertEqual(process.stdout.readline().strip(), 'ready')
                if phase == 'before':
                    self.install(success=False)  # another writer cannot race publication
            finally:
                process.kill()
                self.assertEqual(process.wait(timeout=5), -signal.SIGKILL)

    def test_interrupted_repair(self):
        first = self.install()
        args = ('repair', first.name, self.airship, self.compiler)
        for phase in ('before', 'after'):
            (first / 'index.js').unlink()
            self.interrupt(phase, *args)
            self.cli('flatc', success=phase == 'after')
            self.assertEqual(Path(self.cli(*args)), first)
            self.assertEqual(self.cli('flatc'), '1')

    def test_inflight_airship_keeps_its_compiler_across_upgrade(self):
        self.install()
        cmd = [sys.executable, '-I', SCRIPT, self.root, 'airship', '--hold']
        with subprocess.Popen(cmd, cwd=self.home, env=self.env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as old:
            try:
                # Old Airship is running but hasn't loaded its compiler yet.
                self.assertTrue(select.select([old.stdout], [], [], 30)[0])
                self.assertEqual(old.stdout.read(1), b'R')
                self.airship.write_text(self.airship.read_text().replace('"A"', '"B"'))
                self.compiler.write_text('console.log("2")')
                self.install()
                self.assertEqual(self.cli('airship'), 'B\n2')
                self.assertIsNone(old.poll())
                output, _ = old.communicate(b'G', timeout=30)
                self.assertEqual(old.returncode, 0)
                self.assertEqual(output, b'A\n1\n')
            finally:
                if old.poll() is None:
                    old.kill()
                    old.wait(timeout=5)

    def test_interrupted_upgrade_retry_and_rollback(self):
        first = self.install()
        self.compiler.write_text('console.log("2")')
        for phase, expected in [('before', '1'), ('after', '2')]:
            self.interrupt(phase, 'install', self.pin(), self.airship, self.compiler)
            self.assertEqual(self.cli('flatc'), expected)
            self.install()
            self.assertEqual(self.cli('flatc'), '2')
            self.interrupt(phase, 'rollback')
            if phase == 'before':
                self.assertEqual(self.cli('flatc'), '2')
                self.assertEqual(Path(self.cli('rollback')), first)
            else:
                self.cli('rollback', success=False)  # already consumed
            self.assertEqual(self.cli('flatc'), '1')

    def install_local_dist(self):
        workspace = Path(os.environ['FLAT_LOCAL_WORKSPACE']).resolve()
        install_root = self.root
        self.root = self.home / 'release pair'
        pin = self.cli('package', workspace)
        shutil.copyfile(self.root / 'airship.js', self.airship)
        shutil.copyfile(self.root / 'index.js', self.compiler)
        self.root = install_root
        first = Path(self.cli('install', pin, self.airship, self.compiler))
        self.assertEqual(first.name, pin)
        return first

    @unittest.skipUnless(os.getenv('FLAT_LOCAL_WORKSPACE'), 'requires prebuilt local assets')
    def test_local_dist_edit_break_fix(self):
        self.install_local_dist()
        package = self.home / 'packages/Flat-Core'
        source = package / 'src/app/Main.flat'
        output = package / 'dist/es6/cycle.js'
        airship = ('airship', '--use-links', '-f', 'packages/Flat-Core')
        build = (*airship, 'install', '-t', 'es6', '-r', 'node')

        def create_project():
            source.parent.mkdir(parents=True)
            (package / 'flat.json').write_text(json.dumps({
                'name': 'Cycle', 'version': '0.0.0', 'defaultTarget': 'es6',
                'scripts': {'main': 'node dist/es6/cycle.js'},
                'sources': {'main': {'source': 'src', 'mainClass': 'app/Main',
                                     'outFile': 'cycle.js', 'dependencies': {}}}}))

        def edit(expression):
            source.write_text('''package app
class Main {
    public static score(Int x) -> Int {
        return %s;
    }
    public static main() {
        Int result = score(7);
        external js { console.log(#{result}); }
    }
}
''' % expression)

        def build_and_run(expression, expected):
            edit(expression)
            self.cli(*build)  # Asserts success before running any generated code.
            self.assertEqual(self.cli(*airship, 'run', 'main'), expected)
            return output.read_bytes()

        create_project()
        build_and_run('x + 2', '9')
        build_and_run('x * 3', '21')
        edit('true')
        failure = self.cli(*build, success=False)
        events = (json.loads(line) for line in failure.splitlines() if line.startswith('{'))
        reports = [event for event in events if event.get('schema') == 'flat.compiler.diagnostics.v1']
        self.assertEqual(len(reports), 1, failure)
        self.assertTrue(reports[0]['complete'])
        self.assertEqual(len(reports[0]['records']), 1, failure)
        diagnostic = reports[0]['records'][0]
        self.assertEqual(diagnostic['code'], 'type.return')
        self.assertEqual(diagnostic['message'],
                         "Method 'score' cannot return 'primitive:Bool' as 'primitive:Int'")
        self.assertEqual(Path(diagnostic['source']), source.resolve())
        span = diagnostic['range']
        self.assertEqual((span['startLine'], span['startColumn'],
                          span['endLine'], span['endColumn']), (4, 16, 4, 20))

        # Never run or assume anything about the output of the failed build.
        fixed = build_and_run('x * 4', '28')
        # Generated names include the absolute source path. Reuse it, not dist.
        package.rename(self.home / 'edited')
        create_project()
        self.assertEqual(build_and_run('x * 4', '28'), fixed)

    @unittest.skipUnless(os.getenv('FLAT_LOCAL_WORKSPACE'), 'requires prebuilt local assets')
    def test_local_dist(self):
        first = self.install_local_dist()
        original = self.compiler.read_bytes()
        for invalid in ('process.exit(0)', 'throw Error("incompatible")'):
            self.compiler.write_text(invalid)
            self.install(success=False)
            self.assertIn('Print help information', self.cli('airship', 'help'))
        self.compiler.write_bytes(original)
        (first / 'airship.js').unlink()
        self.cli('repair', first.name, self.airship, self.compiler)
        for phase in ('install', 'upgrade', 'rollback'):
            if phase == 'upgrade':
                with self.compiler.open('a') as stream:
                    stream.write('\n// offline upgrade probe\n')
                self.assertNotEqual(self.install(), first)
            elif phase == 'rollback':
                self.assertEqual(Path(self.cli('rollback')), first)
            self.assertIn('Print help information', self.cli('airship', 'help'))
            self.assertIn('Unsupported compiler argument', self.cli('flatc', '--offline-probe', success=False))
