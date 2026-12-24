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
    def test_capabilities(self):
        writer = WRITER.with_name('Es6TargetCapabilities.flat').read_text()
        methods = writer.split('class {', 1)[1].rsplit('}', 1)[0]
        main = MAIN.replace('calls.diagnoseIntrinsicMember("join", 0)', 'Calls.diagnoseStatement("break")').replace(
            'calls.diagnoseIntrinsicMember("join", 2) != null', 'Calls.diagnoseExpression("literal") == null').replace(
            'calls.diagnoseIntrinsicMember("bad", 0)', 'Calls.diagnoseMetadata("bad")')
        self.check(methods, main, 'diagnoseStatement', 'Model.flat:')

    def test_absence(self):
        writer = WRITER.with_name('Es6CallEmitter.flat').read_text()
        method = writer[writer.index('    public diagnoseIntrinsicMember'):writer.index('    public emitFunctionCall')]
        self.check(method, MAIN, 'diagnoseIntrinsicMember', 'Model.flat:16:16')

    def check(self, method, source, name, location):
        with tempfile.TemporaryDirectory() as tmp:
            main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
            main.write_text(source)
            for invalid in (False, True):
                strict = method.replace('Diagnostic? => null', 'Diagnostic', 1)
                if name == 'diagnoseStatement':
                    strict = strict.replace('if (!supportsStatement(kind))', 'if (supportsStatement(kind)) return null\n        ')
                model.write_text(MODEL.replace('METHOD', strict if invalid else method))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = Path(tmp, first.stem + str(invalid) + '.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1000:]
                        if invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn(f"type.return: Method '{name}' cannot return 'null'", log)
                            self.assertIn(location, log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true true true\n')
