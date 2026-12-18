"""Exercise declaration receivers through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Text {
    public construct(visible Int first) {}
    public matches(Int expected) -> Bool {
        external js { console.log('matches'); }
        return first == expected
    }
}
class Main {
    static trim(Int n) -> Text {
        external js { console.log('trim', #{n}); }
        return Text(n)
    }
    static check(Int n) -> Bool => (let trimmed = trim(n)).first == 1 && trimmed.matches(1)
    public static main() {
        let a = check(0)
        let b = check(1)
        external js { console.log(#{a}, #{b}); }
    }
}
'''


class DeclarationPostfixTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=120)

    def test_receiver_once_and_short_circuit(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10),
                             'trim 0\ntrim 1\nmatches\nfalse true\n')

    def test_invalid_receivers_do_not_emit(self):
        for before, after, diagnostic in [
            ('.first', '.()', "Expected member name after '.'"),
            ('.first', '.missing', "Unknown member 'missing'"),
            ('trimmed.matches(1)', 'trimmed.matches(false)', "No overload of 'matches'"),
            ('let trimmed =', 'let n =', "Duplicate declaration local 'n'"),
        ]:
            with self.subTest(after=after), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(SOURCE.replace(before, after), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
