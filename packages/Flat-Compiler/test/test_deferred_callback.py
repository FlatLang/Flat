"""Callback expectations retain the async bit through construction and storage."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
STORE = '''package probe
class Store<X> { public construct(visible X data) {} }
'''
DEFERRED = '''package probe
class Deferred {
    Store<async func()> action
    public construct(async func()) { action = Store<async func()>(func) }
    public async run() { let async func() = action.data; func() }
}
'''
MAIN = '''package probe
class Main {
    public static create(async func()) => Deferred(func)
    public static async main() {
        let value = Main.create(async { external { await Promise.resolve(); console.log(42); } })
        value.run()
        external { console.log('done'); }
    }
}
'''


class DeferredCallback(unittest.TestCase):
    def check(self, source=MAIN, deferred=DEFERRED, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp, name + '.flat') for name in ('Main', 'Deferred', 'Store')]
            for path, text in zip(files, (source, deferred, STORE)):
                path.write_text(text)
            for i, order in enumerate((files, files[::-1])):
                out = Path(tmp, f'{i}.js')
                result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=30)
                log = result.stdout + result.stderr
                if error:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn(error, log, log[-600:])
                else:
                    self.assertEqual(result.returncode, 0, log[-600:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\ndone\n')

    def test_deferred(self):
        self.check()

    def test_invalid(self):
        self.check(deferred=DEFERRED.replace('async func())', 'async func(,))'), error='invalid-function-syntax')
        self.check(deferred=DEFERRED.replace('let async func()', 'let func()'), error='binding.local-initializer-type')
        for bad in ('null', '42'):
            self.check(source=MAIN.replace('async { external { await Promise.resolve(); console.log(42); } }', bad),
                       error='type.call-no-match')
