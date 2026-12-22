"""Receiver calls inside constructor external callbacks, in either file order."""
import json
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

    def test_static_owner(self):
        source = """package probe
class Main {
    static convert(Int n) -> Int => n + 2
    public static main() {
        let value = 40
        external { console.log(#{convert(value)}); }
    }
}
"""
        for text, span in [(source, None),
                           (source.replace('let value', 'let convert = 1; let value'), (6, 34)),
                           (source.replace('    static convert(Int n) -> Int => n + 2\n', ''), (5, 17))]:
            with self.subTest(span=span), tempfile.TemporaryDirectory() as tmp:
                main, other = Path(tmp, 'Main.flat'), Path(tmp, 'Other.flat')
                main.write_text(text)
                other.write_text('package probe\nclass Other { public static convert(Int n) -> Int => 0 }\n')
                for files in ((main, other), (other, main)):
                    with self.subTest(first=files[0].name):
                        out = files[0].with_suffix('.js')
                        result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main',
                                                 '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = result.stdout + result.stderr
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'] and report['cleanupSettled'], report)
                        self.assertFalse(Path(str(out) + '.flat-incremental.json.lock').exists())
                        if not span:
                            self.assertEqual(result.returncode, 0, log[-800:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n')
                            continue
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        record, = report['records']
                        self.assertEqual(record['code'], 'binding.external-function')
                        self.assertEqual(record['message'], "Unknown external interpolation function 'convert'")
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        line, token = span
                        self.assertEqual(record['range'], dict(startLine=line, endLine=line, startColumn=34,
                            endColumn=48, startTokenIndex=token, endTokenIndex=token + 1))

    def test_deferred_receiver(self):
        self.probe(JOB)

    def test_invalid_calls(self):
        self.probe(JOB.replace('notify()}', 'notify(false)}'), 'No overload')
        self.probe(JOB.replace('notify()}', 'unrelated()}'), 'unrelated')
        self.probe(JOB.replace('external { Promise', 'let notify = 1; external { Promise'),
                   'Unknown external interpolation function')


if __name__ == '__main__':
    unittest.main()
