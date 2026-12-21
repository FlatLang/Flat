"""Compile the real constructor-plan wrapper and helper signature with small IR doubles."""
import json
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
class Identity { visible DeclarationIdentity declaration => DeclarationIdentity(7) }
class BoundFunctionUnit { visible Identity identity = Identity(); public construct(visible Plan? constructorPlan = null) {} }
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
        if (MATCH) return Es6CodeResult(id)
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
            match = writer.split('if (emptyFields && ', 1)[1].split(') continue')[0]
            condition = 'emptyFields && ' + match.replace('call.target', 'functionUnit')
            main.write_text(MAIN.replace('METHOD', method).replace('MATCH', condition))
            model.write_text(MODEL)
            for first, second in ((main, model), (model, main)):
                with self.subTest(first=first.name, bad=bad):
                    out = first.with_suffix('.js')
                    result = subprocess.run(['node', CLI, first, second, '-target', 'es6',
                                             '-main', 'probe/Main', '-o', out], cwd=tmp,
                                            capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if bad:
                        self.assertEqual(result.returncode, 1, log[-1100:])
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'])
                        self.assertEqual(report['diagnosticCount'], 1)
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.call-no-match')
                        self.assertEqual(record['message'],
                                         "No overload of 'emitBody' accepts the supplied receiver and arguments")
                        self.assertEqual(record['source'], str(main.resolve()))
                        self.assertEqual(record['range'], {
                            'startLine': 5, 'startColumn': 22, 'endLine': 5, 'endColumn': 71,
                            'startTokenIndex': 32, 'endTokenIndex': 42,
                        })
                    else:
                        self.assertEqual(result.returncode, 0, log)
                        self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True,
                                                                 timeout=10), 'reset\nreset\nreset\n0 7 -1\n')

    def test_parent_owner(self):
        writer = WRITER.read_text()
        start = writer.index('            let parentType =')
        access = writer[start:writer.index('            let helper =', start)]
        model = MODEL + '''
class Owner { public construct(visible DeclarationIdentity declarationIdentity) {} }
class Target { public construct(visible Owner? ownerType = null) {} }
class Parent { public construct(visible Target target) {} }
class Es6NameMangler { public static mangle(Int value) -> Int { return value } }
'''
        source = '''package probe
class Main {
    public static render(Parent parent) -> Es6CodeResult {
ACCESS
        return Es6CodeResult(parentOwner)
    }
    public static main() {
        let found = render(Parent(Target(Owner(DeclarationIdentity(9)))))
        let absent = render(Parent(Target()))
        external { console.log(#{found.value}, #{absent.value}); }
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            main, dep = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
            dep.write_text(model)
            for index, fragment in enumerate((access, 'let parentOwner = parent.target.ownerType.declarationIdentity.value')):
                main.write_text(source.replace('ACCESS', fragment))
                for first, second in ((main, dep), (dep, main)):
                    with self.subTest(first=first.name, index=index):
                        out = Path(tmp, str(index) + first.stem + '.js')
                        result = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (result.stdout + result.stderr)[-1100:]
                        if index:
                            self.assertNotEqual(result.returncode, 0)
                            self.assertFalse(out.exists())
                            self.assertIn("binding.unresolved-member: Unknown member 'declarationIdentity' on 'nullable:", log)
                        else:
                            self.assertEqual(result.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10), '9 -1\n')

    def test_forwarding(self):
        self.check()

    def test_wrong_identity(self):
        self.check('owner')
        self.check('false')
