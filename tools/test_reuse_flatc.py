import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import reuse_flatc as reuse


class ReuseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        for path in (self.bin / 'node', self.bin / 'java', self.root / 'release'):
            path.write_text(path.name)
        self.enterContext(patch('shutil.which', side_effect=lambda name: self.bin / name))
        self.jar = self.root / 'packages/Flat/target/flatc.jar'
        self.pom = self.root / 'packages/Flat/pom.xml'
        self.java = self.pom.parent / 'src/main/Parser.java'
        self.java.parent.mkdir(parents=True)
        self.java.write_bytes(b'parser')
        self.pom.write_bytes(b'pom')
        for name in reuse.CONFIG:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        for name in ('Flat-Compiler', 'Library'):
            package = self.root / 'packages' / name
            (package / 'src/sub').mkdir(parents=True)
            deps = {'https://github.com/FlatLang/Library.git': 'master'} if name == 'Flat-Compiler' else {}
            sources = {'main': {'source': 'src', 'dependencies': deps},
                       'test': {'source': 'src/**/*_Test*.flat'}, 'flatc': {'dependencies': {}}}
            (package / 'flat.json').write_text(json.dumps(dict(name=name, sources=sources)))
        self.src = package / 'src/sub'
        self.script = self.root / 'original.js'
        self.script.write_bytes(b'compiler')
        self.output = self.root / 'flatc.js'
        self.maven = self.enterContext(patch('subprocess.run', side_effect=self.package))

    def package(self, *args, **kwargs):
        self.jar.parent.mkdir()
        self.jar.write_bytes(b'fresh')

    def test_existing_target_never_blessed(self):
        self.package()
        with self.assertRaisesRegex(ValueError, 'target'):
            reuse.build_java(self.root)
        self.maven.assert_not_called()

    def test_failed_package_with_output(self):
        def fail(*args, **kwargs):
            self.package()
            raise subprocess.CalledProcessError(1, 'mvn')
        self.maven.side_effect = fail
        with self.assertRaises(subprocess.CalledProcessError):
            reuse.build_java(self.root)

    def test_build_input_drift(self):
        def drift(*args, **kwargs):
            self.package()
            self.java.write_bytes(b'changed')
        self.maven.side_effect = drift
        with self.assertRaisesRegex(ValueError, 'changed'):
            reuse.build_java(self.root)

    def test_seed_verification(self):
        seed = reuse.build_java(self.root)
        self.assertIn('-o', self.maven.call_args.args[0])
        self.assertTrue(self.maven.call_args.kwargs['check'])
        self.assertTrue(seed.endswith(':' + hashlib.sha256(b'fresh').hexdigest()))
        reuse.key(self.root, seed)
        for path in (self.java, self.pom, self.jar):
            with self.subTest(path=path):
                old = path.read_bytes()
                stamp = path.stat().st_mtime_ns
                path.write_bytes(b'x' * len(old))
                os.utime(path, ns=(stamp, stamp))
                with self.assertRaisesRegex(ValueError, 'Java seed'):
                    reuse.key(self.root, seed)
                path.write_bytes(old)
        self.maven.assert_called_once()

    def prepare(self):
        self.seed = reuse.build_java(self.root)
        self.receipt = reuse.key(self.root, self.seed) + ':' + hashlib.sha256(b'compiler').hexdigest()

    def copy(self):
        reuse.restore(self.root, self.receipt, self.script, self.output, self.seed)

    def test_hit_and_no_clobber(self):
        self.prepare()
        (self.src / 'Foo_Test.flat').touch()
        (self.root / 'packages/Other').mkdir()
        (self.root / 'packages/Other/App.flat').touch()
        self.copy()
        self.script.write_bytes(b'changed')
        self.assertEqual(self.output.read_bytes(), b'compiler')
        self.script.write_bytes(b'compiler')
        with self.assertRaises(FileExistsError):
            self.copy()

    def test_misses_do_not_publish(self):
        self.prepare()
        for path in [self.java, self.jar, self.src / 'New.flat', self.src.parent.parent / 'flat.json',
                     self.bin / 'node', self.bin / 'java', self.root / 'release', self.script,
                     *(self.root / name for name in reuse.CONFIG)]:
            with self.subTest(path=path):
                old = path.read_bytes() if path.exists() else None
                path.write_bytes((old or b'') + b' ')
                with self.assertRaises(ValueError):
                    self.copy()
                self.assertFalse(self.output.exists())
                if old is None:
                    path.unlink()
                else:
                    path.write_bytes(old)
        (self.src / 'alias').symlink_to(self.script)
        with self.assertRaises(ValueError):
            self.copy()

    def backend_fixture(self):
        self.seed = reuse.build_java(self.root)
        self.backend = self.root / reuse.BACKEND
        self.backend.unlink()
        self.backend.parent.rmdir()
        self.engine = self.backend.parent.parent / 'src/Engine.java'
        self.engine.parent.mkdir()
        self.engine.write_bytes(b'engine')
        (self.engine.parent.parent / 'pom.xml').write_bytes(b'backend')
        self.repo = self.root / 'm2'
        self.repo.mkdir()
        self.registered = self.repo / 'flat/flat/1.0-SNAPSHOT/flat-1.0-SNAPSHOT.jar'

        def build(cmd, **kwargs):
            self.assertIn('-o', cmd)
            self.assertIn(f'-Dmaven.repo.local={self.repo.resolve()}', cmd)
            self.assertTrue(kwargs['check'])
            if 'install:install-file' in cmd:
                self.registered.parent.mkdir(parents=True)
                self.registered.write_bytes(self.jar.read_bytes())
            else:
                self.assertEqual(cmd[-1], 'package')
                self.backend.parent.mkdir()
                self.backend.write_bytes(b'es6')
        self.maven.side_effect = build

    def test_backend_reuse_across_flat_edit_only(self):
        self.backend_fixture()
        receipt = reuse.build_backend(self.root, self.seed, self.repo)
        saved = self.backend.rename(self.root / 'saved.jar')
        before = self.maven.call_count
        (self.src / 'Compiler.flat').write_text('changed')
        reuse.copy_backend(self.root, self.seed, receipt, saved)
        self.assertEqual(self.backend.read_bytes(), b'es6')
        with self.assertRaises(FileExistsError):
            reuse.copy_backend(self.root, self.seed, receipt, saved)
        self.backend.unlink()
        for path in (self.engine, self.engine.parent.parent / 'pom.xml', self.java, self.jar, saved):
            with self.subTest(path=path):
                original = path.read_bytes()
                stamp = path.stat().st_mtime_ns
                path.write_bytes(b'x' * len(original))
                os.utime(path, ns=(stamp, stamp))
                with self.assertRaises(ValueError):
                    reuse.copy_backend(self.root, self.seed, receipt, saved)
                self.assertFalse(self.backend.exists())
                path.write_bytes(original)
        self.assertEqual(self.maven.call_count, before)

    def test_backend_refuses_stale_registration_and_failed_build(self):
        self.backend_fixture()
        build = self.maven.side_effect
        def fail(cmd, **kwargs):
            build(cmd, **kwargs)
            if cmd[-1] == 'package':
                raise subprocess.CalledProcessError(1, cmd)
        self.maven.side_effect = fail
        with self.assertRaises(subprocess.CalledProcessError):
            reuse.build_backend(self.root, self.seed, self.repo)
        with self.assertRaisesRegex(ValueError, 'target'):
            reuse.build_backend(self.root, self.seed, self.repo)
        self.backend.unlink()
        self.backend.parent.rmdir()
        with self.assertRaisesRegex(ValueError, 'registration'):
            reuse.build_backend(self.root, self.seed, self.repo)

    def test_backend_build_input_drift(self):
        self.backend_fixture()
        build = self.maven.side_effect

        def drift(cmd, **kwargs):
            build(cmd, **kwargs)
            if cmd[-1] == 'package':
                self.engine.write_bytes(b'edited')

        self.maven.side_effect = drift
        with self.assertRaisesRegex(ValueError, 'changed'):
            reuse.build_backend(self.root, self.seed, self.repo)

    def test_wrong_registered_jar_stops_before_package(self):
        self.backend_fixture()
        build = self.maven.side_effect

        def wrong(cmd, **kwargs):
            build(cmd, **kwargs)
            self.registered.write_bytes(b'wrong')

        self.maven.side_effect = wrong
        with self.assertRaisesRegex(ValueError, 'registration mismatch'):
            reuse.build_backend(self.root, self.seed, self.repo)
        self.assertFalse(self.backend.exists())
