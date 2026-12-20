"""Compile indexed writes with the public Flat compiler; never reuse emitted JS."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
FIXTURE = PACKAGE / 'test-fixtures/indexed-write-value/Main.flat'


class IndexedWriteTests(unittest.TestCase):
    def compile(self, fixture, output):
        return subprocess.run(['node', PACKAGE / 'dist/es6/index.js', fixture, '-target', 'es6',
                               '-main', 'probe/Main', '-o', output], cwd=output.parent,
                              timeout=30, capture_output=True, text=True)

    def test_evaluates_operands_once_and_returns_the_converted_rhs(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'main.js'
            result = self.compile(FIXTURE, output)
            self.assertEqual(result.returncode, 0, result.stderr)
            run = subprocess.run(['node', output], cwd=tmp, check=True, timeout=10,
                                 capture_output=True, text=True)
            self.assertEqual(run.stdout.strip(), 'RIV 65 67 0 1')

    def test_compound_reads_before_rhs_and_writes_once(self):
        source = FIXTURE.read_text().replace('public put() => owner()[key()] = rhs()',
                                             'public put() { owner()[key()] += rhs(); }')
        source = source.replace('get { reads', "get { external js { process.stdout.write('G'); } reads")
        source = source.replace('set { writes', "set { external js { process.stdout.write('S'); } writes")
        source = source.replace('let result = o.put()', 'o.put()').replace('#{result}, ', '')
        self.check_compound(source, 'RIGVS 67 1 1')

    def test_compound_array_address_is_evaluated_once(self):
        source = """package probe
class Main {
    static owner(Int[] items) -> Int[] { external js { process.stdout.write('R'); } return items; }
    static key() -> Int { external js { process.stdout.write('I'); } return 0; }
    static rhs() -> Int { external js { process.stdout.write('V'); } return 2; }
    public static main() {
        let items = [5]
        owner(items)[key()] += rhs()
        let result = items[0]
        external js { console.log('', #{result}); }
    }
}
"""
        self.check_compound(source, 'RIV 7')
        self.check_compound(source.replace('+= rhs()', '+= false'), diagnostic="Operator '+' is invalid")

    def check_compound(self, source, expected=None, diagnostic=None):
        with tempfile.TemporaryDirectory() as tmp:
            fixture, output = Path(tmp) / 'Main.flat', Path(tmp) / 'main.js'
            fixture.write_text(source)
            result = self.compile(fixture, output)
            if diagnostic:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())
                return
            self.assertEqual(result.returncode, 0, result.stderr)
            run = subprocess.run(['node', output], cwd=tmp, check=True, timeout=10,
                                 capture_output=True, text=True)
            self.assertEqual(run.stdout.strip(), expected)

    def test_invalid_setters_emit_no_artifact(self):
        cases = [
            ('set { writes = writes + 1; stored = value + key; }', '', 'does not declare a setter'),
            ('owner()[key()] = rhs()', 'owner()[true] = rhs()', 'Indexed assignment cannot convert'),
            ('owner()[key()] = rhs()', 'owner()[key()] = true', 'Indexed assignment cannot convert'),
        ]
        for old, new, diagnostic in cases:
            with self.subTest(new=new), tempfile.TemporaryDirectory() as tmp:
                source = FIXTURE.read_text()
                self.assertEqual(source.count(old), 1)
                fixture, output = Path(tmp) / 'Main.flat', Path(tmp) / 'main.js'
                fixture.write_text(source.replace(old, new))
                result = self.compile(fixture, output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
