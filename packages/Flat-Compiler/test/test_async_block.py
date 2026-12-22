"""Check scheduling and async callback contracts through the public compiler."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
FIXTURE = PACKAGE / 'test-fixtures/async-block/Main.flat'


class AsyncBlockTests(unittest.TestCase):
    def compile_fixture(self, source, output):
        return subprocess.run(['node', PACKAGE / 'dist/es6/index.js', source, '-target', 'es6',
                               '-main', 'probe/Main', '-o', output], cwd=output.parent,
                              timeout=30, capture_output=True, text=True)

    def test_try_callback_returns_after_cleanup(self):
        template = '''package probe
class Marker {}
class Main {
    static async from<T>(async action() -> T) -> T { return action() }
    public static async main() {
        let marker = Marker()
        let result = Main.from<Marker>(async {
            try { BODY } catch (Object error) { return marker }
            finally { external js { console.log('cleanup'); } }
        })
        external js { console.log(#{result} === #{marker}); }
    }
}
'''
        for body in ('return marker', 'throw marker', 'return false', 'missing()'):
            with self.subTest(body=body), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'Main.flat'
                source.write_text(template.replace('BODY', body))
                output = Path(tmp) / 'main.js'
                result = self.compile_fixture(source, output)
                if body in ('return marker', 'throw marker'):
                    self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-900:])
                    self.assertEqual(subprocess.check_output(['node', '--unhandled-rejections=strict', output],
                                                             text=True, timeout=10), 'cleanup\ntrue\n')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(output.exists())
                    log = result.stdout + result.stderr
                    if body == 'return false':
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'], report)
                        self.assertEqual(report['diagnosticCount'], 1)
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.callback-return')
                        self.assertEqual(Path(record['source']).resolve(), source.resolve())
                        self.assertEqual(record['range'], {
                            'startLine': 8, 'startColumn': 26, 'endLine': 8, 'endColumn': 31,
                            'startTokenIndex': 59, 'endTokenIndex': 60,
                        })
                    else:
                        self.assertIn("No overload of 'from'", log)

    def test_deferred_invocation_capture_and_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'main.js'
            result = self.compile_fixture(FIXTURE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            run = subprocess.run(['node', '--unhandled-rejections=strict', output], cwd=tmp,
                                 timeout=10, check=True, capture_output=True, text=True)
            self.assertEqual(run.stdout.splitlines(), ['scheduled', 'body', 'tick', 'resolved',
                                                       'scheduled', 'tick', 'caught'])

    def test_sync_parameter_rejects_explicit_async_without_emission(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'Main.flat'
            source.write_text(FIXTURE.read_text().replace('async action()', 'action()'))
            output = Path(tmp) / 'main.js'
            result = self.compile_fixture(source, output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No overload of 'from'", result.stdout + result.stderr)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
