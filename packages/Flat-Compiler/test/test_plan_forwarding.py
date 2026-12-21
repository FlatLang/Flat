"""Compile the real constructor-plan wrapper and helper signature with small IR doubles."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / 'Flat-Compiler/dist/es6/index.js'
WRITER = ROOT / 'Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6ConstructorPlanEmitter.flat'
MODEL = '''package probe
class DeclarationIdentity { public construct(visible Int value) {} }
class Plan { public preBaseStatements() -> Int { return 7 } }
class BoundFunctionUnit { public construct(visible Plan? constructorPlan = null) {} }
class Es6BackendDiagnostic { public construct(String code, String message) {} }
class BoundTypeUnit {}
class Es6ExpressionOrchestrator {
    public resetOwner() { external { console.log('reset'); } }
}
class Es6CodeResult { public construct(visible Int value = -1, visible Es6BackendDiagnostic? diagnostic = null) {} }
'''
MAIN = '''package probe
class Main {
METHOD
        let id = plan.preBaseStatements()
        if (emptyFields && id == emptyFields.value) return Es6CodeResult(7)
        return Es6CodeResult(0)
    }
    public static main() {
        let emitter = Main()
        let unit = BoundFunctionUnit(Plan())
        let owner = BoundTypeUnit()
        let kept = emitter.emit(unit, owner)
        let skipped = emitter.emit(unit, owner, DeclarationIdentity(7))
        let missing = emitter.emit(BoundFunctionUnit(), owner)
        external { console.log(#{kept.value}, #{skipped.value}, #{missing.value}); }
    }
}
'''


class PlanForwarding(unittest.TestCase):
    def check(self, bad=None):
        writer = WRITER.read_text()
        method = writer[writer.index('    public emit('):writer.index('        let naming =')]
        if bad:
            method = method.replace('expressions, emptyFields)', 'expressions, ' + bad + ')')
        with tempfile.TemporaryDirectory() as tmp:
            main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
            main.write_text(MAIN.replace('METHOD', method))
            model.write_text(MODEL)
            for first, second in ((main, model), (model, main)):
                with self.subTest(first=first.name, bad=bad):
                    out = first.with_suffix('.js')
                    result = subprocess.run(['node', CLI, first, second, '-target', 'es6',
                                             '-main', 'probe/Main', '-o', out], cwd=tmp,
                                            capture_output=True, text=True, timeout=60)
                    log = (result.stdout + result.stderr)[-1100:]
                    if bad:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        self.assertIn("Method Main.emit token 5: No overload of 'emitBody'", log)
                    else:
                        self.assertEqual(result.returncode, 0, log)
                        self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True,
                                                                 timeout=10), 'reset\nreset\nreset\n0 7 -1\n')

    def test_forwarding(self):
        self.check()

    def test_wrong_identity(self):
        self.check('owner')
        self.check('false')
