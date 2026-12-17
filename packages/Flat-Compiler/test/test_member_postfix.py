"""Qualified postfix updates through the public Flat compiler and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Gate {
    visible var Int entryCount = 4
    public select() -> Gate {
        external js { console.log('select'); }
        return this
    }
}
class Main {
    public static main() {
        let gate = Gate()
        gate.entryCount++
        let old = gate.select().entryCount--
        let current = gate.entryCount
        external js { console.log(#{old}, #{current}); }
    }
}
'''


class MemberPostfixTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=60)

    def test_receiver_once_and_previous_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=15),
                             'select\n5 4\n')

    def test_invalid_storage_does_not_emit(self):
        for before, after, diagnostic in [
            ('var Int', 'Int', "mutable field 'entryCount' at 41"),
            ('var Int entryCount = 4', 'var Bool entryCount = false', 'numeric'),
            ('var Int', 'var Int?', 'numeric'),
            ('gate.entryCount++', 'let invalid = gate?.entryCount++', 'Safe postfix update'),
            ('gate.entryCount++', 'gate.missing++', "Unknown member 'missing'"),
            ('gate.entryCount++', 'gate.select()++', 'Assignment requires'),
        ]:
            with self.subTest(after=after), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(SOURCE.replace(before, after), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stderr + result.stdout)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
