"""Exercise newline-separated safe calls through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

FLATC = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Exports {
    public emit(Int value) -> Int { external js { console.log(#{value}); } return value }
}
class Source {
    public construct(visible Exports defaultExports) {}
}
class Main {
    static choose() -> Source? => null
    public static main() {
        let dependencySource = choose() ?: Source(Exports())
        dependencySource?.defaultExports?.emit(1)
        dependencySource?.defaultExports?.emit(2)
        let absent = choose()
        absent?.defaultExports?.emit(3)
    }
}
'''


class SafeFallbackChainTests(unittest.TestCase):
    def test_safe_calls_after_fallback(self):
        for suffix in ['.emit(1)', '.emit(1 +)', '.missing(1)']:
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(SOURCE.replace('.emit(1)', suffix))
                out = Path(tmp) / 'main.js'
                result = subprocess.run(['node', FLATC, src, '-target', 'es6', '-main', 'probe/Main',
                                         '-o', out], cwd=tmp, capture_output=True, text=True, timeout=120)
                if suffix == '.emit(1)':
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '1\n2\n')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn('invalid-expression-syntax' if suffix == '.emit(1 +)' else "No overload of 'missing'",
                                  result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
