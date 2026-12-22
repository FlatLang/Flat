"""The intrinsic validator returns no diagnostic on success."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, WRITER

MODEL = '''package probe
class Es6BackendDiagnostic { public construct(visible String code, String message) {} }
class Calls {
METHOD
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let calls = Calls()
        let valid = calls.diagnoseIntrinsicMember("join", 0) == null
        let arity = calls.diagnoseIntrinsicMember("join", 2) != null
        let unknown = calls.diagnoseIntrinsicMember("bad", 0) != null
        external { console.log(#{valid}, #{arity}, #{unknown}); }
    }
}
'''


class IntrinsicDiagnostic(unittest.TestCase):
    def test_absence(self):
        writer = WRITER.with_name('Es6CallEmitter.flat').read_text()
        method = writer[writer.index('    public diagnoseIntrinsicMember'):writer.index('    public emitFunctionCall')]
        with tempfile.TemporaryDirectory() as tmp:
            main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
            main.write_text(MAIN)
            for invalid in (False, True):
                model.write_text(MODEL.replace('METHOD', method.replace('Diagnostic? => null', 'Diagnostic') if invalid else method))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = Path(tmp, first.stem + str(invalid) + '.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1000:]
                        if invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("type.return: Method 'diagnoseIntrinsicMember' cannot return 'null'", log)
                            self.assertIn('Model.flat:16:16', log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true true true\n')
