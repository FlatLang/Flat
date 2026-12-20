"""Offline CLI tests. Set FLAT_LOCAL_WORKSPACE to exercise existing dist files too."""
import os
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
        self.airship.write_text('console.log("A"); require(process.argv[process.argv.indexOf("--flatc-script")+1])')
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

    @unittest.skipUnless(os.getenv('FLAT_LOCAL_WORKSPACE'), 'requires prebuilt local assets')
    def test_local_dist(self):
        packages = Path(os.environ['FLAT_LOCAL_WORKSPACE']) / 'packages'
        shutil.copyfile(packages / 'Airship/dist/airship.js', self.airship)
        shutil.copyfile(packages / 'Flat-Compiler/dist/es6/index.js', self.compiler)
        first = self.install()
        for phase in ('install', 'upgrade', 'rollback'):
            if phase == 'upgrade':
                with self.compiler.open('a') as stream:
                    stream.write('\n// offline upgrade probe\n')
                self.assertNotEqual(self.install(), first)
            elif phase == 'rollback':
                self.assertEqual(Path(self.cli('rollback')), first)
            self.assertIn('Print help information', self.cli('airship', 'help'))
            self.assertIn('Unsupported compiler argument', self.cli('flatc', '--offline-probe', success=False))
