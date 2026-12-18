"""Exercise selected nested declarations through the public compiler and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'


class NestedOverlay(unittest.TestCase):
    def compile_sources(self, files, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sources = []
            for name, body in files.items():
                source = root / name
                source.write_text(body if body.startswith('package ') else 'package probe\n' + body)
                sources.append(source)
            output = root / 'main.js'
            for order in (sources, sources[::-1]):
                result = subprocess.run(['node', COMPILER, *order, '-target', 'es6', '-main',
                                         'probe/Main', '-o', output], cwd=root, capture_output=True,
                                        text=True, timeout=90)
                log = result.stdout + result.stderr
                if error:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, log)
                    self.assertFalse(output.exists())
                    continue
                self.assertEqual(result.returncode, 0, log[-1000:])
                if order == sources:
                    expected = output.read_bytes()
                    output.unlink()
                else:
                    self.assertEqual(output.read_bytes(), expected)
                    return subprocess.check_output(['node', output], cwd=root, text=True, timeout=10)

    def test_namespace_import_of_trait_overlay(self):
        files = {
            'Main.flat': '''import streams
class Sink implements OutputStream {}
class Main { public static main() {
    let sink = Sink()
    let n = sink.write() + sink.capture()
    external js { console.log(#{n}); }
} }''',
            'OutputStream.flat': 'package streams\ntrait OutputStream { public write() -> Int { return 2 } }',
            'OutputStream.js.flat': 'package streams\ntrait OutputStream { public capture() -> Int { return 3 } }',
        }
        self.assertEqual(self.compile_sources(files), '5\n')
        overlay = files.pop('OutputStream.js.flat')
        self.compile_sources(dict(files, **{'Other.js.flat': overlay}), 'binding.import-ambiguous')
        self.compile_sources(dict(files, **{'OutputStream.js.flat': overlay.replace('capture', 'write')}),
                             'Duplicate interface overlay method')
        self.compile_sources(dict(files, **{'OutputStream.js.flat': overlay.replace('OutputStream', 'OutputStream<T>')}),
                             'Incompatible interface overlay')

    def test_js_only_children_are_scoped_to_their_owners(self):
        files = {'Main.flat': '''class Main { public static main() {
            let a = File.read(); let b = Other.read(); external js { console.log(#{a}, #{b}); }
        } }'''}
        for owner, value in [('File', 11), ('Other', 22)]:
            files[owner + '.flat'] = 'class ' + owner + ' {}'
            files[owner + '.js.flat'] = 'class ' + owner + ''' {
                public static read() -> Int { return FileGlobal.read(); }
                public static class FileGlobal {
                    visible static var Int n = 0
                    async static { n = ''' + str(value) + '''; }
                    public static read() -> Int { return n; }
                }
            }'''
        self.assertEqual(self.compile_sources(files), '11 22\n')

    def test_invalid_children(self):
        for suffix, base, child, error in [
                ('js', '', 'class X {} class X {}', 'Duplicate nested type'),
                ('js', 'public static class X {}', 'public class X {}', 'Incompatible nested class overlay'),
                ('es6', '', 'public static class X {}', 'Unmatched nested class overlay')]:
            with self.subTest(child=child, suffix=suffix):
                self.compile_sources({'Main.flat': 'class Main { public static main() {} ' + base + ' }',
                                      'Main.' + suffix + '.flat': 'class Main { ' + child + ' }'}, error)
