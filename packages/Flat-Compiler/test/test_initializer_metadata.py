"""Static initializer arguments must preserve class identity through generated ES6."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Class {}
class Other {}
class Logger {
    public construct(visible Class? owner = null, visible Int: level = 1) {}
}
class Main {
    static Logger log = Logger(Main.class)
    public static main() {
        let result = log.owner
        let level = log.level
        let expected = Main.class
        let other = Other.class
        external js { console.log(#{result} === #{expected}, #{result} !== #{other}, #{level}); }
    }
}
'''


class InitializerMetadata(unittest.TestCase):
    def check(self, source, error=None, threads=1):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            out = src.with_suffix('.js')
            src.write_text(source)
            result = subprocess.run(['node', CLI, src, '-threads', str(threads), '-target', 'es6',
                                     '-main', 'probe/Main', '-o', out], cwd=tmp,
                                    capture_output=True, text=True, timeout=60)
            log = result.stdout + result.stderr
            if error:
                self.assertNotEqual(result.returncode, 0, log)
                self.assertIn(error, log)
                self.assertFalse(out.exists())
                if 'Missing.class' in source:
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(record['code'], 'binding.type-unresolved')
                    self.assertIn(error, record['message'])
                    self.assertIn('Missing', record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (8, 32, 8, 45))
            else:
                self.assertEqual(result.returncode, 0, log)
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true true 1\n')

    def test_nullable_constructor_argument(self):
        for threads in (1, 3):
            self.check(SOURCE, threads=threads)

    def test_reject_invalid_metadata_arguments(self):
        for source in (SOURCE.replace('Main.class)', 'Missing.class)'),
                       SOURCE.replace('Class? owner', 'Other? owner'),
                       SOURCE.replace('Logger(Main.class)', 'Logger(Main.class, 2)')):
            with self.subTest(source=source):
                self.check(source, "No overload of 'Logger'")
