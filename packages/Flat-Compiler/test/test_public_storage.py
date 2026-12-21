"""A public var and matching constructor parameter share one storage slot."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
STREAM = '''package probe
class Stream {
    public var Int contentWidth = 80
    public construct(public Int contentWidth = 80) {}
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let a = Stream()
        let b = Stream(24)
        external js { console.log(#{a.contentWidth}, #{b.contentWidth}); }
        b.contentWidth = 36
        external js { console.log(#{a.contentWidth}, #{b.contentWidth}); }
    }
}
'''


class PublicStorage(unittest.TestCase):
    def probe(self, source, failure=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ('Main.flat', 'Stream.flat')]
            files[0].write_text(MAIN if not failure or failure == 'binding.inaccessible-field' else
                                'package probe\nclass Main { public static main() {} }\n')
            files[1].write_text(source)
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = (result.stdout + result.stderr)[-1300:]
                if failure:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn(failure, log)
                else:
                    self.assertEqual(result.returncode, 0, log)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '80 24\n80 36\n')

    def test_static_default(self):
        source = STREAM.replace('public Int contentWidth = 80', 'public Int contentWidth = Defaults.width')
        defaults = 'class Defaults { public static Int width = 80 }\n'
        self.probe(source + defaults)
        self.probe(source + defaults.replace('public static', 'static'), 'not visible')
        self.probe(source + defaults.replace('Int width = 80', 'Bool width = false'), 'cannot convert')

    def test_shared_storage(self):
        self.probe(STREAM)

    def test_conflicts(self):
        for modifier in ('private var Int', 'public var Long', 'public static var Int'):
            with self.subTest(modifier=modifier):
                self.probe(STREAM.replace('public var Int', modifier), "Constructor parameter conflicts with field 'contentWidth'")

    def test_private(self):
        self.probe(STREAM.replace('public var', 'private var').replace('public Int', 'private Int'),
                   'binding.inaccessible-field')
