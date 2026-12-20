import hashlib
import json
from pathlib import Path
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
        self.receipt = reuse.key(self.root) + ':' + hashlib.sha256(b'compiler').hexdigest()

    def copy(self):
        reuse.restore(self.root, self.receipt, self.script, self.output)

    def test_hit_and_no_clobber(self):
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
        for path in [self.src / 'New.flat', self.src.parent.parent / 'flat.json',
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
