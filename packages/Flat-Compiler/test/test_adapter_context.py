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
    def test_array_storage_scope(self):
        adapter = ADAPTER.read_text()
        storage = adapter.split('static constructorStorage(', 1)[1].split(' {', 1)[0]
        materialize = adapter.split('public static materializeArrayLiteral(', 1)[1].split(' {', 1)[0]
        body = adapter.split('var Bool rejected', 1)[1]
        guard = body.split('let contextualArray =', 1)[1].split('try {', 1)[0].splitlines()[-2]
        calls = body.split('let destination = arrayStorageType(required)', 1)[1].split('} catch', 1)[0]
        model = MODEL.replace('class CallableSignature {}', '''class Kind { visible String value => "constructor" }
class CallableSignature { visible Kind callableKind => Kind() }
class SemanticType {}
class GenericInstanceSemanticType extends SemanticType {}''').split('class PrimitiveStringAdapter')[0]
        main = '''package probe
class Main {
    static constructorStorage(STORAGE {
        external js { console.log("storage"); }
        return argument
    }
    public static materializeArrayLiteral(MATERIALIZE {
        external js { console.log("literal"); }
        return value
    }
    public static run(PrimitiveResolvedDeclarationContext? context) -> Int {
        let scope = context
        let sourceArguments = [PrimitiveExpressionSyntax()]
        let index = 0
        let contextualArray = true
        let candidate = CallableSignature()
        let argument = BoundExpression()
        let destination = GenericInstanceSemanticType()
        let hierarchy = TypeHierarchyComponent()
        let callables = [candidate]
        let enclosingReceiver = UserClassSemanticType()
        let adapted = BoundExpression[]
GUARD
CALLS
        }
        return adapted.count
    }
    public static main() {
        let a = run(PrimitiveResolvedDeclarationContext())
        let b = run(null)
        external js { console.log(#{a}, #{b}); }
    }
}
'''.replace('STORAGE', storage).replace('MATERIALIZE', materialize).replace('GUARD', guard).replace('CALLS', calls)
        test_guard_write.GuardWrite.check(self, main, support=model, expected='storage\nliteral\n1 0\n')

    def test_required_named_edge(self):
        binder = BINDER.read_text()
        body = binder.split('    constructorEdge(String name,', 1)[1].split('        let direct =', 1)[1]
        body = '        let direct =' + body.split('\n    }', 1)[0]
        main = '''package probe
class Main {
    static namedConstructorEdge(Int name, Int candidates, Int arguments, Int named, Int range, Int[]? sources) -> Edge? {
        if (sources) return Edge(2)
        if (name == 1) return Edge(1)
        return null
    }
    static select(Int name) -> Edge {
        let candidates = 0
        let arguments = 0
        let named = 0
        let range = 0
        let sources = [1]
BODY
    }
    public static main() {
        let first = select(1).id
        let second = select(2).id
        external js { console.log(#{first}, #{second}); }
    }
}
'''.replace('BODY', body)
        model = '''package probe
class Edge { public construct(visible Int id) {} }
class Exception { public construct(visible String message) {} }
'''
        test_guard_write.GuardWrite.check(self, main, support=model, expected='1 2\n')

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
