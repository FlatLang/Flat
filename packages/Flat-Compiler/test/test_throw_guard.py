"""Check guarded throw identity and reject unproved nullable operands."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package probe
class Main {
    static check(Marker? value) {
        let failure = value
        if (failure != null) { throw failure }
    }
    public static main() {
        check(null)
        let marker = Marker()
        try { check(marker) }
        catch (Object caught) { external js { console.log(#{caught} === #{marker}); } }
    }
}
'''


class GuardedThrow(unittest.TestCase):
    def probe(self, source, reject=False):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ('Main.flat', 'Marker.flat')]
            files[0].write_text(source)
            files[1].write_text('package probe\nclass Marker {}\n')
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = (result.stdout + result.stderr)[-1100:]
                if reject:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn('Bound throw requires a throwable reference value', log)
                else:
                    self.assertEqual(result.returncode, 0, log)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true\n')

    def test_present_and_absent(self):
        self.probe(MAIN)

    def test_unproved(self):
        for statement in ('throw failure', 'if (failure == null) { throw failure }',
                          'if (value != null) { value = null; throw value }', 'throw null'):
            with self.subTest(statement=statement):
                self.probe(MAIN.replace('if (failure != null) { throw failure }', statement), True)


if __name__ == '__main__':
    unittest.main()
