"""Compile the production fromResolve method against observable native callbacks."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
CLI = PACKAGE.parent / 'Flat-Compiler/dist/es6/index.js'
OVERLAY = (PACKAGE / 'src/flat/future/Future.js.flat').read_text()
START = OVERLAY.index('    public static fromResolve<')
END = OVERLAY.index('\n    }\n', START) + len('\n    }\n')
METHOD = OVERLAY[START:END]
FUTURE = '''package probe
class Exception {}
class Future<TType> {
    native var Object resolveFunc
    native var Object rejectFunc
    construct() {
        external {
            #{resolveFunc} = value => console.log('resolve', value);
            #{rejectFunc} = error => console.log('reject', error === globalThis.marker);
        }
    }
''' + METHOD + '}\n'
MAIN = '''package probe
class Main {
    public static main() {
        let marker = Exception()
        external { globalThis.marker = #{marker}; }
        let job = Future.fromResolve<Int>(async { _resolve(42); _reject(marker); })
    }
}
'''


class ResolveBridge(unittest.TestCase):
    def probe(self, main=MAIN, future=FUTURE, failure=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ('Main.flat', 'Future.flat')]
            for path, source in zip(files, (main, future)):
                path.write_text(source)
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = (result.stdout + result.stderr)[-1300:]
                if failure:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn(failure, log)
                else:
                    self.assertEqual(result.returncode, 0, log)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                     'resolve 42\nreject true\n')

    def test_native_callbacks(self):
        self.probe()

    def test_invalid_payloads(self):
        for call in ('_resolve(false)', '_reject(42)', '_reject(null)'):
            with self.subTest(call=call):
                self.probe(MAIN.replace('_resolve(42); _reject(marker)', call), failure="No overload of 'fromResolve'")

    def test_untyped_storage_is_not_a_flat_callback(self):
        self.probe(future=FUTURE.replace('return future', 'let bad(TType value) = future.resolveFunc\n        return future'),
                   failure="Local initializer type mismatch for 'bad'")


if __name__ == '__main__':
    unittest.main()
