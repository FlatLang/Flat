"""Use native as a local name, distinct from target-annotated calls."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class PrimitiveNativeSyntax {
    public construct(visible Int target, visible Int nativeName) {}
}
class Main {
    static read(PrimitiveNativeSyntax value) -> Int {
        let native = (PrimitiveNativeSyntax)value
        return native.target + native.nativeName
    }
    public static main() {
        let result = read(PrimitiveNativeSyntax(3, 4))
        external js { console.log(#{result}); }
    }
}
'''


class NativeLocalTest(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=60)

    def test_cast_local_and_member_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '7\n')

    def test_invalid_forms_do_not_emit(self):
        for source, diagnostic in [
            (SOURCE.replace('(PrimitiveNativeSyntax)value', 'native[] call()'), 'Expected native target'),
            (SOURCE.replace('(PrimitiveNativeSyntax)value', ';'), 'initializer requires a value'),
            (SOURCE.replace('native.target', 'native.missing'), 'missing'),
        ]:
            with self.subTest(diagnostic=diagnostic), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(source, output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())
