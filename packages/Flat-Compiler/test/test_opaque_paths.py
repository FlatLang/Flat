"""Bind external paths by declaration, never by ambient host names."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
FILE = '''package io
class File {
    public static class FileGlobal { visible static Int fs = 17 }
    public construct(visible Text location) {}
}
'''
MAIN = '''package app
import io
class Main {
    public static ensure(File directory) {
        external { console.log(#{File.FileGlobal.fs}, #{directory.location.chars.data}); }
    }
    public static main() { ensure(File(Text(Buffer(41)))) }
}
'''


class OpaquePaths(unittest.TestCase):
    def check(self, model=FILE, main=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, dep = Path(tmp, 'Main.flat'), Path(tmp, 'File.flat')
            src.write_text(main)
            dep.write_text(model)
            text, buffer = Path(tmp, 'Text.flat'), Path(tmp, 'Buffer.flat')
            text.write_text('package io\nclass Text { public construct(visible Buffer chars) {} }\n')
            buffer.write_text('package io\nclass Buffer { public construct(visible Int data) {} }\n')
            files = [src, dep, text, buffer]
            for order in (files, files[::-1]):
                first = order[0]
                with self.subTest(first=first.name):
                    out = first.with_suffix('.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6',
                                             '-main', 'app/Main', '-o', out], cwd=tmp,
                                            capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        report = next(json.loads(row) for row in log.splitlines()
                                      if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        record, = report['records']
                        self.assertEqual(record['code'], error)
                        self.assertEqual(Path(record['source']).resolve(), src.resolve())
                        self.assertEqual(record['range']['startLine'], 5)
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True,
                                                                 cwd=tmp, timeout=10), '17 41\n')

    def test_paths(self):
        self.check()

    def test_strict(self):
        self.check(FILE.replace('visible static', 'static'), error='binding.inaccessible-field')
        self.check(FILE.replace('visible static', 'visible'), error='binding.unresolved-member')
        self.check(FILE.replace('public static class', 'private static class'), error='binding.import-private')
        self.check(main=MAIN.replace('File.FileGlobal.fs', 'File.FileGlobal.absent'),
                   error='binding.unresolved-member')
        self.check(main=MAIN.replace('location.chars', 'location.missing'),
                   error='binding.unresolved-member')
        self.check(main=MAIN.replace('File directory', 'File File').replace('directory.location', 'File.location'),
                   error='binding.unresolved-member')
