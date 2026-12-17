"""Exercise an ordinary range helper nested inside another call."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Span {
    public range(Int first, Int last) -> Int {
        external js { console.log('range', #{first}, #{last}); }
        return last - first
    }
    public range(Bool first, Bool last) -> Int => 99
    public record(Int width) -> Int => width + 10
    public symbol(Int ordinal) -> Int {
        return record(range(ordinal, ordinal + 1))
    }
}
class Main {
    public static main() {
        let span = Span()
        let result = span.symbol(7)
        external js { console.log(#{result}); }
    }
}
'''


class RangeCallTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=60)

    def test_nested_range_selects_instance_overload_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            run = subprocess.run(['node', output], cwd=tmp, timeout=10, check=True,
                                 capture_output=True, text=True)
            self.assertEqual(run.stdout.splitlines(), ['range 7 8', '11'])

    def test_empty_range_uses_declared_defaults(self):
        source = SOURCE.replace('Int first, Int last', 'Int first = 0, Int last = 1').replace(
            'range(ordinal, ordinal + 1)', 'range()')
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(source, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            run = subprocess.run(['node', output], cwd=tmp, timeout=10, check=True,
                                 capture_output=True, text=True)
            self.assertEqual(run.stdout.splitlines(), ['range 0 1', '11'])

    def test_malformed_and_unmatched_range_do_not_emit(self):
        for operand, diagnostic in [('', 'Expected call argument'), ('"bad"', "Unknown function 'range'")]:
            with self.subTest(operand=operand), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(SOURCE.replace('ordinal + 1', operand), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stderr + result.stdout)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
