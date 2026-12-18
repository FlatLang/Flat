"""Verify mutable aliases through public flatc and generated Node execution."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class State {
    var Int _count = 3
    visible var Int count <=> _count
    public change(Int n) { count = n }
    public read() => _count
}
class Main {
    public static main() {
        let state = State()
        let a = state.count
        state.change(7)
        let b = state.count
        state.count = 9
        let c = state.read()
        external js { console.log(#{a}, #{b}, #{c}); }
    }
}
'''


class PropertyAlias(unittest.TestCase):
    def check_source(self, source, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            out = src.with_suffix('.js')
            src.write_text(source)
            result = subprocess.run(['node', CLI, src, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                    cwd=tmp, capture_output=True, text=True, timeout=60)
            log = result.stdout + result.stderr
            if error:
                self.assertNotEqual(result.returncode, 0, log[-900:])
                self.assertIn(error, log, log[-900:])
                self.assertFalse(out.exists())
            else:
                self.assertEqual(result.returncode, 0, log[-900:])
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '3 7 9\n')

    def test_shared_storage(self):
        self.check_source(SOURCE)

    def test_array_alias_and_backing_name_collision(self):
        self.check_source(SOURCE.replace('var Int _count = 3', 'var Int[] value = [3]')
                          .replace('Int count <=> _count', 'Int[] count <=> value')
                          .replace('count = n', 'count = [n]').replace('=> _count', '=> value[0]')
                          .replace('state.count = 9', 'state.count = [9]')
                          .replace('= state.count\n', '= state.count[0]\n'))

    def test_invalid_aliases(self):
        for old, new, error in [('<=> _count', '<=> 3', 'Expected mutable property target'),
                                ('<=> _count', '<=> missing', 'missing'),
                                ('visible var', 'visible', 'count'),
                                ('state.count = 9', 'state.count = true', 'count='),
                                ('state.count = 9', 'state._count = 9', 'not visible')]:
            with self.subTest(new=new):
                self.check_source(SOURCE.replace(old, new), error)
