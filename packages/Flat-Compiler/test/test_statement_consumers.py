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

    def test_statement_decisions(self):
        generic = ORCHESTRATOR.split('value.requiredType, value.value, value.conversion))', 1)[1]
        generic = generic.split('                result = expressions.expressions.emitGenericResult', 1)[0]
        scoped = ORCHESTRATOR.split('let body = emitAll(caseValue.statementValues())', 1)[1].split('return body', 1)[1].split('            cases +=', 1)[0]
        hoisted = EMITTER.split('public emitInitializedLocal(', 1)[1].split('let name = expressions.storageName(statement.local.symbolIdentity.value)', 1)[1].split('        return Es6CodeResult', 1)[0]
        for name, decision, bad, method in [
            ('generic', generic + ' return true }\n        return false',
             'return expressions.returnDeclaration.kind() == "generic-parameter"', 'kind'),
            ('switch', scoped + '        return scoped',
             'return expressions.namePlan.hasNativeStorage()', 'hasNativeStorage'),
            ('local', hoisted + '        return hoisted',
             'return expressions.namePlan.hoisted("x")', 'hoisted'),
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

    def test_scope_match(self):
        match = NAMES.split('    public matches(', 1)[1].split('\n    }', 1)[0]
        lookup = NAMES.split('    public scopeFor(', 1)[1].split(' -> Es6NativeScope', 1)[0]
        call = NAMES.split('scopes.firstOrNull((candidate) => ', 1)[1].split('\n', 1)[0][:-1]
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
class Main {
    public construct(visible Es6NativeScope candidate) {}
    public scopeFor(LOOKUP -> Bool { return CALL }
    public static main() {
        let node = BoundStatement()
        let lambda = BoundLambdaExpression()
        let plain = Main(Es6NativeScope([node]))
        let owned = Main(Es6NativeScope([node], lambda))
        let a = plain.scopeFor([node])
        let b = owned.scopeFor([node], lambda)
        let c = owned.scopeFor([node])
        let d = owned.scopeFor([node], BoundLambdaExpression())
        let e = plain.scopeFor([BoundStatement()])
        external { console.log(#{a}, #{b}, #{c}, #{d}, #{e}); }
    }
}
'''.replace('MATCH', match).replace('LOOKUP', lookup).replace('CALL', call)
        strict = source.replace('other, BoundLambdaExpression? lambda', 'other, BoundLambdaExpression lambda')
        self.replay(strict, model, None, 'matches')
        self.replay(source, model, 'true true false false false\n')
