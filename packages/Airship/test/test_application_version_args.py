"""Exercise linked package selection via Airship's public, non-executing debug path."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

AIRSHIP = Path(__file__).resolve().parents[1] / 'dist/airship.js'


class VersionArguments(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.packages = self.root / 'packages'
        self.home = self.root / 'home'
        self.home.mkdir()
        self.compiler = self.root / 'unused.js'
        self.compiler.write_text('throw Error("debug must not execute the compiler");')
        self.core = self.packages / 'Flat-Core'
        self.package(self.core, 'not-the-core-name', 'selected')
        self.app = self.packages / 'client'
        self.package(self.app, 'Flat-Core', 'src')

    def package(self, path, name, source, dependencies=None):
        (path / source).mkdir(parents=True, exist_ok=True)
        main = dict(source=source, mainClass='probe/Main', dependencies=dependencies or {})
        (path / 'flat.json').write_text(json.dumps(dict(name=name, version='7.8.9-test',
                                                       defaultTarget='es6', sources=dict(main=main))))

    def debug(self, *forwarded, reject=None):
        cmd = ['node', AIRSHIP, '--debug', '--use-links', '-f', self.app, '--flatc-runtime',
               'flat', '--flatc-script', self.compiler, 'install', '-t', 'es6']
        if forwarded:
            cmd.extend(['--', *forwarded])
        result = subprocess.run(cmd, cwd=self.root, env={**os.environ, 'FLAT_HOME': str(self.home)},
                                capture_output=True, text=True, timeout=30)
        log = result.stdout + result.stderr
        if reject:
            self.assertNotEqual(result.returncode, 0, log)
            self.assertIn(reject, log)
            return
        self.assertEqual(result.returncode, 0, log)
        line, = [line for line in result.stdout.splitlines() if str(self.compiler) in line and '-target' in line]
        return shlex.split(line)

    def test_linked_identity_and_selected_source(self):
        args = self.debug('--threads', '2')
        for key, expected in (('-core-source', str(self.core / 'selected')), ('-app-version', '7.8.9-test')):
            self.assertEqual(args.count(key), 1, args)
            self.assertEqual(args[args.index(key) + 1], expected)
        self.assertEqual(args[args.index('-l') + 1], str(self.core / 'selected'))
        self.assertNotIn('-app-props', args)
        self.assertEqual(args[-2:], ['--threads', '2'])

    def test_local_lookalike_does_not_designate(self):
        # A root building Core has no implicit Git edge. A local dependency with
        # the very same manifest name and suffix must not supply one either.
        self.app = self.core
        local = self.root / 'local/Flat-Core'
        self.package(local, 'Flat-Core', 'src')
        self.package(self.app, 'client', 'selected', {str(local): 'local'})
        args = self.debug()
        self.assertIn(str(local / 'src'), args)
        self.assertNotIn('-core-source', args)
        self.assertNotIn('-app-version', args)

    def test_selected_source_cannot_escape_dependency(self):
        selected = self.core / 'selected'
        outside = self.root / 'outside'
        selected.rename(outside)
        selected.symlink_to(outside, target_is_directory=True)
        self.debug(reject='contained Core dependency source')

    def test_forwarded_metadata_rejected(self):
        for key in ('-core-source', '-app-version'):
            with self.subTest(key=key):
                self.debug(key, 'other', reject='cannot be forwarded')
