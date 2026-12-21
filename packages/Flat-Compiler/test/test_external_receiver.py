"""Receiver calls inside constructor external callbacks, in either file order."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package probe
class Main {
    public static main() { let a = Job<Int>(7); let b = Job<Int>(9); }
    public unrelated() {}
}
'''
JOB = '''package probe
class Job<T> {
    public construct(visible Int id) {
        external { Promise.reject(1).catch(() => { #{notify()}; }); }
    }
    notify() { external { console.log(#{id}); } }
}
'''


class ExternalReceiver(unittest.TestCase):
    def probe(self, job, failure=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ('Main.flat', 'Job.flat')]
            for path, text in zip(files, (MAIN, job)):
                path.write_text(text)
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = (result.stdout + result.stderr)[-1100:]
                if failure:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn(failure, log)
                else:
                    self.assertEqual(result.returncode, 0, log)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '7\n9\n')

    def test_deferred_receiver(self):
        self.probe(JOB)

    def test_invalid_calls(self):
        self.probe(JOB.replace('notify()}', 'notify(false)}'), 'No overload')
        self.probe(JOB.replace('notify()}', 'unrelated()}'), 'unrelated')
        self.probe(JOB.replace('external { Promise', 'let notify = 1; external { Promise'),
                   'Unknown external interpolation function')


if __name__ == '__main__':
    unittest.main()
