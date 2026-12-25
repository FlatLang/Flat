"""Replay the constructor edge against the adapter's actual declared call boundary."""
import unittest

import test_guard_write
from test_declaration_context import BINDER

ADAPTER = BINDER.with_name('PrimitiveStringAdapter.flat')
MODEL = '''package probe
class CallableSignature {}
class BoundExpression {}
class PrimitiveResolvedDeclarationContext {}
class TypeHierarchyComponent {}
class SourceRange {}
class PrimitiveExpressionSyntax {}
class UserClassSemanticType {}
class PrimitiveMemberCallSyntax {}
class BoundCallExpression { public construct(visible Bool present) {} }
class PrimitiveStringAdapter {
    SIGNATURE {
        return BoundCallExpression(context != null)
    }
}
'''
MAIN = '''package probe
class Main {
    FIELD
    public run(PrimitiveResolvedDeclarationContext? scope) -> Bool {
        declarationContext = scope
        let name = "Box"
        let candidates = CallableSignature[]
        let arguments = BoundExpression[]
        let constructors = CallableSignature[]
        let typeHierarchy = TypeHierarchyComponent()
        let range = SourceRange()
        let sources = PrimitiveExpressionSyntax[]
        EDGE
        return call.present
    }
    public static main() {
        let binder = Main()
        let hit = binder.run(PrimitiveResolvedDeclarationContext())
        let absent = binder.run(null)
        external js { console.log(#{hit}, #{absent}); }
    }
}
'''


class AdapterContext(unittest.TestCase):
    def test_constructor_edge(self):
        binder = BINDER.read_text()
        field = next(line.strip() for line in binder.splitlines() if line.endswith(' declarationContext')
                     and 'var PrimitiveResolvedDeclarationContext' in line)
        edge = binder.split('    constructorEdge(String name,', 1)[1].split('if (named.isEmpty) {', 1)[1]
        edge = edge.split('return BoundConstructorDelegation(', 1)[0].strip()
        signature = 'public static call(' + ADAPTER.read_text().split('public static call(', 1)[1].split(' {', 1)[0]
        main = MAIN.replace('FIELD', field).replace('EDGE', edge)
        test_guard_write.GuardWrite.check(self, main, support=MODEL.replace('SIGNATURE', signature),
                                          expected='true false\n')
        required = signature.replace('PrimitiveResolvedDeclarationContext? context',
                                     'PrimitiveResolvedDeclarationContext context')
        test_guard_write.GuardWrite.check(self, main,
            ('type.call-no-match', "No overload of 'call'", (13, 83, 13, 101), (77, 78)),
            support=MODEL.replace('SIGNATURE', required))
