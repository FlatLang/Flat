"""Check the writer's optional scope boundary without weakening required calls."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, WRITER

MODEL = '''package probe
class Es6NativeScope {}
class Plan {
    public referenceName(String identity, SCOPE scope) -> String {
        if (scope) return "hidden"
        return identity
    }
}
class Symbol { visible String value => "local" }
class Expression { public construct(visible Symbol? staticOwner = null) {} visible Symbol symbolIdentity => Symbol() }
class Es6NameMangler { public static mangle(String identity) -> String { return identity } }
'''
MAIN = '''package probe
class Main {
    public static render(Expression expression, Plan? namePlan, Es6NativeScope? scope) -> String {
BODY
        return CODE
    }
    public static main() {
        let plain = render(Expression(), Plan(), null)
        let hidden = render(Expression(), Plan(), Es6NativeScope())
        let fallback = render(Expression(Symbol()), null, null)
        external { console.log(#{plain}, #{hidden}, #{fallback}); }
    }
}
'''


class NativeReference(unittest.TestCase):
    def test_storage(self):
        writer = WRITER.with_name('Es6ExpressionOrchestrator.flat').read_text()
        method = writer.split('    public storageName(', 1)[1].split('    public setNamePlan', 1)[0]
        model = '''package probe
class Plan { public storageName(String identity) -> String { return "planned" } }
class Es6NameMangler { public static mangle(String identity) -> String { return identity } }
'''
        source = '''package probe
class Main {
    visible var Plan? namePlan = null
    public storageName(METHOD
    public static main() {
        let target = Main()
        let fallback = target.storageName("plain")
        target.namePlan = Plan()
        let planned = target.storageName("plain")
        external { console.log(#{fallback}, #{planned}); }
    }
}
'''
        for invalid in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                main, types = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                types.write_text(model)
                main.write_text(source.replace('METHOD', 'String identity) -> String => namePlan.storageName(identity)' if invalid else method))
                for first, second in ((main, types), (types, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = first.with_suffix('.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1000:]
                        if invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("type.call-no-match: No overload of 'storageName'", log)
                            self.assertIn('Main.flat:4:', log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'plain planned\n')

    def test_reset(self):
        writer = WRITER.with_name('Es6ExpressionOrchestrator.flat').read_text()
        fields = '\n'.join(line for line in writer.splitlines() if line.startswith('    visible var '))
        reset = writer.split('    public resetOwner() {')[1].split('\n    }')[0]
        fixture = '''package probe
class Es6NativeScope {}
class Es6NativeNamePlan {}
class CallableSignature {}
class SemanticType {}
'''
        source = '''package probe
class Main {
FIELDS
    var Int temporaryOrdinal
    var String temporaryPrefix = "tmp"
    public construct() { lexicalScope = null }
    public resetOwner() {
RESET
    }
    public run() -> Bool {
        lexicalScope = Es6NativeScope()
        namePlan = Es6NativeNamePlan()
        continueTarget = "continue"
        breakTarget = "break"
        returnDeclaration = SemanticType()
        returnBoxingConstructor = CallableSignature()
        resetOwner()
        return !lexicalScope && !namePlan && !continueTarget && !breakTarget && !returnDeclaration && !returnBoxingConstructor
    }
    public static main() {
        let cleared = Main().run()
        external { console.log(#{cleared}); }
    }
}
'''
        for invalid in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                model.write_text(fixture)
                selected = fields.replace('Es6NativeScope?', 'Es6NativeScope') if invalid else fields
                main.write_text(source.replace('FIELDS', selected).replace('RESET', reset))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = first.with_suffix('.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = run.stdout + run.stderr
                        if invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertFalse(out.exists())
                            report, = (json.loads(line) for line in log.splitlines()
                                       if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                            self.assertTrue(report['complete'] and report['cleanupSettled'], report)
                            record, = report['records']
                            self.assertEqual(record['code'], 'binding.field-assignment-type')
                            self.assertEqual(record['message'], "Field assignment type mismatch for 'lexicalScope'")
                            self.assertEqual(Path(record['source']).resolve(), main.resolve())
                            self.assertEqual(record['range'], dict(startLine=11, startColumn=41, endLine=11,
                                endColumn=45, startTokenIndex=59, endTokenIndex=60))
                        else:
                            self.assertEqual(run.returncode, 0, log[-1100:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true\n')

    def test_scope(self):
        plan = WRITER.with_name('Es6NativeNamePlan.flat').read_text()
        scope = plan.split('public referenceName(String identity, ')[1].split(' scope)')[0]
        expression = WRITER.with_name('Es6ExpressionEmitter.flat').read_text()
        body = expression.split('reference emission requires an expression")\n')[1].split('        return Es6CodeResult')[0]
        code = expression.split('reference emission requires an expression")\n')[1].split('return Es6CodeResult(code: ')[1].split(')\n    }')[0]
        for invalid in ('', 'scope', 'owner'):
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                model.write_text(MODEL.replace('SCOPE', 'Es6NativeScope' if invalid == 'scope' else scope))
                main.write_text(MAIN.replace('BODY', body).replace('CODE', 'expression.staticOwner.value' if invalid == 'owner' else code))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = first.with_suffix('.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1000:]
                        if invalid == 'owner':
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("binding.unresolved-member: Unknown member 'value'", log)
                            self.assertIn('Main.flat:', log)
                            self.assertFalse(out.exists())
                        elif invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("type.call-no-match: No overload of 'referenceName'", log)
                            self.assertIn('Main.flat:4:', log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'local hidden local.local\n')
