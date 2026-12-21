"""Exercise the JS factory allocation in isolation from native promise plumbing."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'src/flat/future/Future.js.flat'
CLI = Path(os.environ.get('FLATC_SCRIPT', SOURCE.parents[4] / 'Flat-Compiler/dist/es6/index.js')).resolve()


class FactoryAllocation(unittest.TestCase):
    def test_method_type(self):
        for name in ('from', 'fromResolve'):
            allocation = SOURCE.read_text().split(f'public static {name}<', 1)[1].splitlines()[1].strip()
            for line in (allocation, 'let future = Future<Bool>()', 'let future = Future()'):
                with self.subTest(factory=name, line=line), tempfile.TemporaryDirectory() as tmp:
                    files = [Path(tmp) / path for path in ('Main.flat', 'Future.flat')]
                    files[0].write_text('''package probe
class Main {
    public static main() {
        let item = Future.make(42)
        let result = item.echo(7)
        external js { console.log(#{result}); }
    }
}
''')
                    files[1].write_text('''package probe
class Future<TType> {
    public construct() {}
    public echo(TType value) -> TType => value
    public static make<TType>(TType input) -> Future<TType> {
        ''' + line + '''
        return future
    }
}
''')
                    for i, inputs in enumerate((files, files[::-1])):
                        out = Path(tmp) / f'out{i}.js'
                        result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (result.stdout + result.stderr)[-900:]
                        if line == allocation:
                            self.assertEqual(result.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '7\n')
                        else:
                            self.assertNotEqual(result.returncode, 0)
                            self.assertFalse(out.exists())
                            expected = "Method 'make' cannot return" if '<Bool>' in line else "No overload of 'Future'"
                            self.assertIn(expected, log)


if __name__ == '__main__':
    unittest.main()
