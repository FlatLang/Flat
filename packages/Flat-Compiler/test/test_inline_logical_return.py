"""Exercise unbraced logical returns through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Main {
    static right(Bool flag) -> Bool {
        external js { process.stdout.write('R'); }
        return flag
    }
    static check(Bool active, Bool left, Bool flag) -> Bool {
        if (active) return left ||
            right(flag) &&
            (flag ? true : false)
        return false
    }
    public static main() {
        let first = check(true, true, false)
        let second = check(true, false, true)
        let third = check(true, false, false)
        let last = check(false, false, true)
        external js { console.log(#{first}, #{second}, #{third}, #{last}); }
    }
}
'''


class InlineLogicalReturn(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=60)

    def test_short_circuit_and_following_return(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            run = subprocess.check_output(['node', output], cwd=tmp, text=True, timeout=10)
            self.assertEqual(run, 'RRtrue true false false\n')

    def test_missing_operand_does_not_emit(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            source = SOURCE.replace('right(flag) &&\n            (flag ? true : false)', ';')
            result = self.compile_source(source, output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Expected primitive expression', result.stdout + result.stderr)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
