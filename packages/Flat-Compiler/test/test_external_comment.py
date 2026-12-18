"""Comment annotation holes preserve the adjacent dynamic import operand."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Main {
    public static async main() {
        let module = "./local.mjs"
        external {
            const mod = await import(#{[Comment "@vite-ignore"]}#{module.chars.data});
            console.log(mod.default);
        }
    }
}
'''


class ExternalComment(unittest.TestCase):
    def probe(self, annotation, expected=None):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(SOURCE.replace('[Comment "@vite-ignore"]', annotation))
            (Path(tmp) / 'local.mjs').write_text('export default 42;')
            output = Path(tmp) / 'main.js'
            result = subprocess.run(['node', COMPILER, src, '-target', 'es6', '-main', 'probe/Main',
                                     '-o', output], cwd=tmp, capture_output=True, text=True, timeout=30)
            log = result.stdout + result.stderr
            if expected is None:
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(output.exists())
                diagnostic = next(json.loads(line) for line in log.splitlines()
                                  if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                record, = diagnostic['records']
                self.assertEqual(record['code'], 'invalid-external-comment')
                self.assertEqual(record['range']['startLine'], 6)
                return record['range']['startColumn']
            self.assertEqual(result.returncode, 0, log[-900:])
            self.assertIn('import(/* ' + expected + ' */', output.read_text())
            self.assertEqual(subprocess.check_output(['node', output], cwd=tmp, text=True, timeout=10), '42\n')

    def test_import(self):
        self.probe('[Comment "@vite-ignore"]', '@vite-ignore')
        self.probe(r'[Comment "} \" */ */"]', r'} \" *\/ *\/')

    def test_invalid(self):
        self.assertEqual(self.probe('[Comment module]'), 49)
        self.probe('[Comment "one" "two"]')
        self.probe('[Comment "one"]$')
