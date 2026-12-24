"""Compile nullable statement-writer decisions from their production sources."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, WRITER

ORCHESTRATOR = WRITER.with_name('Es6StatementOrchestrator.flat').read_text()
EMITTER = WRITER.with_name('Es6StatementEmitter.flat').read_text()
NAMES = WRITER.with_name('Es6NativeNamePlan.flat').read_text()
MODEL = '''package probe
class Declaration {
    public construct(visible String tag) {}
    public kind() -> String { return tag }
}
class Plan {
    public construct(visible Bool active) {}
    public hasNativeStorage() -> Bool { return active }
    public accessorDeclaration(String identity) -> String { return "bridge" }
    public hoisted(String identity) -> Bool { return active && identity == "x" }
}
class Owner {
    visible var Declaration? returnDeclaration = null
    visible var Plan? namePlan = null
}
class Symbol { visible String value => "x" }
class Local { visible Symbol symbolIdentity => Symbol() }
class Statement { visible Local local => Local() }
'''


class StatementConsumers(unittest.TestCase):
    def replay(self, source, model, expected, rejected=None):
        with tempfile.TemporaryDirectory() as tmp:
            main, types = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
            main.write_text(source)
            types.write_text(model)
            for first, second in ((main, types), (types, main)):
                with self.subTest(first=first.name, rejected=rejected):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main',
                                          'probe/Main', '-o', out], cwd=tmp, text=True,
                                         capture_output=True, timeout=60)
                    log = run.stdout + run.stderr
                    if rejected:
                        self.assertEqual(run.returncode, 1, log[-1000:])
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'], report)
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.call-no-match')
                        self.assertIn("No overload of '" + rejected + "'", record['message'])
                        self.assertEqual(record['source'], str(main.resolve()))
                        continue
                    self.assertEqual(run.returncode, 0, log[-1000:])
                    self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True,
                                                             timeout=10), expected)

    def test_transfer_owner_before_arguments(self):
        transfer = ORCHESTRATOR.split('let edge = ((BoundConstructorTransfer)statement).edge', 1)[1]
        guard = transfer.split('let arguments = edge.argumentValues()', 1)[0]
        read = transfer.split('let owner = ', 1)[1].splitlines()[0]
        model = '''package probe
class Identity { visible String value => "selected" }
class Owner { visible Identity declarationIdentity => Identity() }
class Target { public construct(visible Owner? ownerType) {} }
class Edge {
    public construct(visible Target target) {}
    public argumentValues() { external { console.log('args'); } }
}
class Es6NameMangler { public static mangle(String value) -> String => value }
class Es6BackendDiagnostic { public construct(visible String code, String message) {} }
class Es6CodeResult {
    public construct(visible Es6BackendDiagnostic diagnostic) {}
}
'''
        source = '''package probe
class Main {
    public static emit(Edge edge) -> Es6CodeResult {
GUARD
        edge.argumentValues()
        let owner = READ
        return Es6CodeResult(Es6BackendDiagnostic(owner, "ok"))
    }
    public static main() {
        let missing = emit(Edge(Target(null))).diagnostic.code
        let present = emit(Edge(Target(Owner()))).diagnostic.code
        external { console.log(#{missing}, #{present}); }
    }
}
'''
        self.replay(source.replace('GUARD', guard).replace('READ', read), model,
                    'args\nes6.missing-constructor-owner selected\n')

    def test_statement_decisions(self):
        generic = ORCHESTRATOR.split('value.requiredType, operand, conversion))', 1)[1]
        generic = generic.split('                result = expressions.expressions.emitGenericResult', 1)[0]
        cases = ORCHESTRATOR.split('let body = emitAll(caseValue.statementValues())', 1)[1]
        scoped = cases.split('return body', 1)[1].split('            cases +=', 1)[0]
        for name, decision, bad, method in [
            ('generic', generic + ' return true }\n        return false',
             'return expressions.returnDeclaration.kind() == "generic-parameter"', 'kind'),
            ('switch', scoped + '        return scoped',
             'return expressions.namePlan.hasNativeStorage()', 'hasNativeStorage'),
        ]:
            with self.subTest(decision=name):
                source = '''package probe
class Main {
    public static testDecision(Owner expressions, Statement statement) -> Bool {
DECISION
    }
    public static main() {
        let owner = Owner()
        let absent = testDecision(owner, Statement())
        owner.returnDeclaration = Declaration("other")
        owner.namePlan = Plan(false)
        let inactive = testDecision(owner, Statement())
        owner.returnDeclaration = Declaration("generic-parameter")
        owner.namePlan = Plan(true)
        let active = testDecision(owner, Statement())
        external { console.log(#{absent}, #{inactive}, #{active}); }
    }
}
'''
                self.replay(source.replace('DECISION', bad), MODEL, None, method)
                self.replay(source.replace('DECISION', decision), MODEL, 'false false true\n')

    def test_local_accessors(self):
        # Keep the guards and accessor expression, without requiring String.plus.
        source = '''package probe
class Main {
    public static render(Owner expressions, Statement statement) -> String {
DECISION
    }
    public static main() {
        let owner = Owner()
        let plain = render(owner, Statement())
        owner.namePlan = Plan(false)
        let bridged = render(owner, Statement())
        owner.namePlan = Plan(true)
        let hoisted = render(owner, Statement())
        external { console.log(#{plain}, #{bridged}, #{hoisted}); }
    }
}
'''
        for kind in ('Initialized', 'Uninitialized'):
            with self.subTest(kind=kind):
                method = EMITTER.split('public emit' + kind + 'Local(', 1)[1].split('\n    }', 1)[0]
                decision = method.split('let name = expressions.storageName(statement.local.symbolIdentity.value)', 1)[1]
                guard, result = decision.split('        return Es6CodeResult', 1)
                guard = guard.replace('return Es6CodeResult(code: "")', 'return ""')
                accessor = result.rsplit(' +\n', 1)[1].strip()[:-1]
                self.replay(source.replace('DECISION', guard + '        return ' + accessor),
                            MODEL, ' bridge \n')
        bad = 'if (expressions.namePlan.hoisted("x")) return ""\n        return "bridge"'
        self.replay(source.replace('DECISION', bad), MODEL, None, 'hoisted')

    def test_scope_match(self):
        match = NAMES.split('    public matches(', 1)[1].split('\n    }', 1)[0]
        lookup = NAMES.split('    public scopeFor(', 1)[1].split('\n\n', 1)[0]
        model = '''package probe
class BoundStatement {}
class BoundLambdaExpression {}
'''
        source = '''package probe
class Es6NativeScope {
    public construct(visible BoundStatement[] values, visible BoundLambdaExpression? lambda = null) {}
    public matches(MATCH
    }
}
class Scopes {
    public construct(visible Es6NativeScope candidate) {}
    public firstOrNull(test(Es6NativeScope scope) -> Bool) -> Es6NativeScope? {
        if (test(candidate)) return candidate
        return null
    }
}
class Main {
    public construct(visible Scopes scopes) {}
    public scopeFor(LOOKUP
    public static main() {
        let node = BoundStatement()
        let lambda = BoundLambdaExpression()
        let plain = Main(Scopes(Es6NativeScope([node])))
        let owned = Main(Scopes(Es6NativeScope([node], lambda)))
        let a = plain.scopeFor([node])
        let b = owned.scopeFor([node], lambda)
        let c = owned.scopeFor([node])
        let d = owned.scopeFor([node], BoundLambdaExpression())
        let e = plain.scopeFor([BoundStatement()])
        external { console.log(#{a} === #{plain.scopes.candidate}, #{b} === #{owned.scopes.candidate}, #{c} == null, #{d} == null, #{e} == null); }
    }
}
'''.replace('MATCH', match).replace('LOOKUP', lookup)
        strict = source.replace('other, BoundLambdaExpression? lambda', 'other, BoundLambdaExpression lambda')
        # The invalid callback rejects its enclosing overload.
        self.replay(strict, model, None, 'firstOrNull')
        self.replay(source, model, 'true true true true true\n')
