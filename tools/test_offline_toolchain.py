"""Offline CLI tests. Set FLAT_LOCAL_WORKSPACE to exercise existing dist files too."""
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
        self.airship = self.home / 'airship.js'
        self.compiler = self.home / 'index.js'
        # State-machine double only. The local_dist test uses unmodified real tools.
        self.airship.write_text(r"""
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

    def install(self, success=True):
        return Path(self.cli('install', self.airship, self.compiler, success=success))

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

    def test_interrupted_upgrade_retry_and_rollback(self):
        first = self.install()
        self.compiler.write_text('console.log("2")')
        for phase, expected in [('before', '1'), ('after', '2')]:
            self.interrupt(phase, 'install', self.airship, self.compiler)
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

    @unittest.skipUnless(os.getenv('FLAT_LOCAL_WORKSPACE'), 'requires prebuilt local assets')
    def test_local_dist(self):
        packages = Path(os.environ['FLAT_LOCAL_WORKSPACE']) / 'packages'
        shutil.copyfile(packages / 'Airship/dist/airship.js', self.airship)
        shutil.copyfile(packages / 'Flat-Compiler/dist/es6/index.js', self.compiler)
        first = self.install()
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
