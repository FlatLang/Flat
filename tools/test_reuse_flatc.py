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
