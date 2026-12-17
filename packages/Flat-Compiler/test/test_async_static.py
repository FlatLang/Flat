"""Public compiler to Node: static dependencies, re-entry and rejection."""
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'


class AsyncStatic(unittest.TestCase):
    def run_roots(self, action):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sources = {
                'A': '''visible static Int seed = 7;
                    static { Int n = Z.value; external js { console.log('A', #{n}); } }
                    async static { external js { await Promise.resolve(); console.log('last'); } }''',
                'Z': '''visible static var Int value = 0
                    async static { Int n = A.seed;
                        external js { console.log('start', #{n}); await Promise.resolve(); ''' + action + ''' }
                        value = load();
                    }
                    static { external js { console.log('second'); } }
                    public static async load() -> Int {
                        external js { await Promise.resolve(); }
                        return 9;
                    }''',
                'Main': '''public static main() { external js { console.log('main'); } }''',
            }
            files = []
            for name, body in sources.items():
                source = root / (name + '.flat')
                source.write_text('package app\nclass ' + name + ' {\n' + body + '\n}')
                files.append(source)
            output = root / 'main.js'
            for order in (files, files[::-1]):
                result = subprocess.run(['node', COMPILER, *order, '-target', 'es6', '-main',
                                         'app/Main', '-o', output], cwd=tmp, capture_output=True,
                                        text=True, timeout=90)
                self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1100:])
                if order == files:
                    expected = output.read_bytes()
                else:
                    self.assertEqual(output.read_bytes(), expected)
                if order == files:
                    output.unlink()
            return subprocess.run(['node', output], cwd=tmp, capture_output=True, text=True, timeout=10)

    def test_mixed_cycle_waits_once_before_main(self):
        result = self.run_roots("console.log('ready');")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'start 7\nready\nsecond\nA 9\nlast\nmain\n')

    def test_rejection_stops_dependents_and_main(self):
        result = self.run_roots("throw Error('blocked');")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('blocked', result.stderr)
        self.assertEqual(result.stdout, 'start 7\n')
