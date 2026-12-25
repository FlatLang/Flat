"""Run the production named-edge text branch inside its operand loop."""
import unittest

import test_native_scope as harness
from test_runtime_location import BINDER

MODEL = '''package probe
class Syntax { public construct(visible Int id) {} }
class Named { public construct(visible Syntax value) {} }
class Context {}
class Kind { public kind() -> String { return "string" } }
class BoundExpression {
    visible Kind semanticType => Kind()
    public construct(visible Int id) {}
}
class PrimitiveStringAdapter {
    public static storageText(Syntax source, BoundExpression argument, Int target, Context scope,
                              Int constructors, Int typeHierarchy) -> BoundExpression {
        external { console.log(#{source.id}, #{target}); }
        return BoundExpression(source.id)
    }
}
class Binder {
    public construct(visible Context? declarationContext = null) {}
    public edge(Syntax[]? sources, Named[] named, BoundExpression[] arguments) -> Int {
        let scope = declarationContext
        let positional = arguments.count - named.count
        let edgeTypes = [10, 20, 30]
        let constructors = 0
        let typeHierarchy = 0
        var Int i
        var Int total
        for (argument in arguments) {
            let slot = i == 0 ? 0 : 2
BODY
            total += operand.id
            i++
        }
        return total
    }
}
'''
MAIN = '''package probe
class Main { public static main() {
    let binder = Binder(Context())
    let values = [BoundExpression(1), BoundExpression(2)]
    let labels = [Named(Syntax(35))]
    let inputs = [Syntax(7)]
    let direct = binder.edge(null, labels, values)
    let missing = Binder().edge(inputs, labels, values)
    let adapted = binder.edge(inputs, labels, values)
    external { console.log(#{direct}, #{missing}, #{adapted}); }
} }
'''


class DelegationText(unittest.TestCase):
    check = harness.NativeScope.check

    def test_sources(self):
        source = BINDER.read_text().split('    namedConstructorEdge(String name,', 1)[1]
        branch = source[source.index('                var BoundExpression operand = argument'):
                        source.index('                let conversion = TypeConversions.classify')]
        self.check(MODEL.replace('BODY', branch), '7 10\n35 30\n3 3 42\n', main_source=MAIN)
        bad = 'var BoundExpression operand = BoundExpression(sources[i].id)'
        self.check(MODEL.replace('BODY', bad), None, 'Cannot index a nullable receiver', main_source=MAIN)
