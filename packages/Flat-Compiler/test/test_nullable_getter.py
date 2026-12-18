"""Nullable getter result and storage must remain distinct declarations."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Snapshot {
    visible String? mainClass => ownedMainClass
    var String? ownedMainClass
    public construct(String? name = null) { ownedMainClass = name }
}
class Main {
    public static main() {
        let missing = Snapshot().mainClass
        let present = Snapshot("app/Main").mainClass
        external js { if (#{missing} != null) throw Error('missing'); console.log(#{present}); }
    }
}
'''


class NullableGetter(unittest.TestCase):
    def test_getter(self):
        for suffix in ['?', '? ?']:
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(SOURCE.replace('String? mainClass', 'String' + suffix + ' mainClass'))
                out = src.with_suffix('.js')
                result = subprocess.run(['node', CLI, src, '-target', 'es6', '-main', 'probe/Main',
                                         '-o', out], cwd=tmp, capture_output=True, text=True, timeout=30)
                log = result.stdout + result.stderr
                if suffix == '?':
                    self.assertEqual(result.returncode, 0, log[-750:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'app/Main\n')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    record, = next(json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))['records']
                    self.assertEqual(record['code'], 'invalid-class-syntax')
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endColumn']), (3, 21, 22))
