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
    def probe(self, source, failure=None, main=MAIN):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ('Main.flat', 'Stream.flat')]
            files[0].write_text(main if not failure or failure == 'binding.inaccessible-field' else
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

    def test_inferred_forwarder(self):
        source = STREAM.replace('80) {}', '''80) {}
    public width(Bool select) => width(24)
    public width(Int value, Int extra = 0) -> Int { contentWidth = value + extra; return contentWidth; }''')
        main = MAIN.replace('let b = Stream(24)', 'let b = Stream(11)\n        b.width(true)')
        self.probe(source, main=main)
        self.probe(source.replace('width(24)', 'width(select)'), 'Cyclic inferred')
        self.probe(source.replace('width(24)', 'width(null)'), "Argument 0 of 'null' is incompatible with 'primitive:Int'")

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
