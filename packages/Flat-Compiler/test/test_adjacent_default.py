"""An unmodified method following a call must keep its default and body."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Factory {
    static Int IDENTIFIER = 7;
    wrap(Int value) -> Int => value
    previous() -> Int => wrap(2)
    token(
        Int value,
        Bool symbol,
        Int column,
        Int explicitType = Factory.IDENTIFIER
    ) -> Int {
        let type = symbol ? 3 : explicitType
        return value + column + type
    }
    public run() -> Int => token(previous(), false, 1) + token(1, false, 2, 11)
}
class Main {
    public static main() {
        let result = Factory().run()
        external js { console.log(#{result}); }
    }
}
'''


class AdjacentDefaultTests(unittest.TestCase):
    def test_default_and_override(self):
        for value, error in [('Factory.IDENTIFIER', None), ('', 'Expected default parameter value'),
                             ('"bad"', "cannot convert to 'primitive:Int'")]:
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'Main.flat'
                source.write_text(SOURCE.replace('Factory.IDENTIFIER', value))
                output = source.with_suffix('.js')
                result = subprocess.run(['node', CLI, source, '-target', 'es6', '-main', 'probe/Main',
                                         '-o', output], cwd=tmp, capture_output=True, text=True, timeout=60)
                diagnostics = result.stdout + result.stderr
                if error:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, diagnostics)
                    self.assertFalse(output.exists())
                else:
                    self.assertEqual(result.returncode, 0, diagnostics)
                    self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '24\n')


if __name__ == '__main__':
    unittest.main()
