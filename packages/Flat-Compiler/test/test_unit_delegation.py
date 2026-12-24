"""Compile the unit writer's delegation branch against observable argument results."""
import unittest

import test_native_scope as harness

MODEL = '''package probe
class Result { public construct(visible Int code, visible Bool emitted = true) {} }
class Edge {
    public construct(visible Result result, visible Int target) {}
    public argumentValues() -> Result { return result }
}
class FunctionUnit { public construct(visible Edge? constructorDelegation = null) {} }
class Renderer {
    public emitArguments(Result result) -> Result { return result }
    public render(FunctionUnit functionUnit) -> Result {
BODY
        return Result(arguments.code + target)
    }
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let writer = Renderer()
        let absent = writer.render(FunctionUnit())
        let present = writer.render(FunctionUnit(Edge(Result(40), 2)))
        let failure = Result(-1, false)
        let forwarded = writer.render(FunctionUnit(Edge(failure, 2)))
        external { console.log(#{absent.code}, #{present.code}, #{forwarded} === #{failure}); }
    }
}
'''


class UnitDelegation(unittest.TestCase):
    check = harness.NativeScope.check

    def test_delegation(self):
        source = harness.WRITER.with_name('Es6UnitOrchestrator.flat').read_text()
        branch = source.split('    emitConstructorDelegation(', 1)[1].split('-> Es6CodeResult {', 1)[1]
        branch = branch.split('return Es6CodeResult(code: arguments.setup', 1)[0]
        branch = branch.replace('Es6CodeResult(code: "")', 'Result(0)').replace('statements.expressions.', '')
        branch = branch.replace('Es6NameMangler.mangle(', '(').replace('.target.identity.declaration.value', '.target')
        self.check(MODEL.replace('BODY', branch), '0 42 true\n', main_source=MAIN)
        for bad, diagnostic in [('functionUnit.constructorDelegation.argumentValues()', "No overload of 'argumentValues'"),
                                ('Result(functionUnit.constructorDelegation.target)', "binding.unresolved-member: Unknown member 'target'")]:
            self.check(MODEL.replace('BODY', 'return ' + bad).replace('return Result(arguments.code + target)', ''),
                       None, diagnostic, main_source=MAIN)
