"""Replay the class binder's trait-property gate against its required signature."""
import unittest

from test_array_signatures import BINDER
import test_guard_write

MODEL = '''package probe
class PrimitiveResolvedDeclarationContext {}
class TypeHierarchyComponent {}
class BoundFieldUnit {}
class BoundFunctionUnit {}
class UserClassSemanticType {}
class Names { public construct(visible Bool isNotEmpty) {} }
class PrimitiveClassSyntax {
    public construct(visible Bool active) {}
    public implementedTypeNames() -> Names {
        external js { console.log("names"); }
        return Names(active)
    }
}
'''
MAIN = '''package probe
class Main {
SIGNATURE
        external js { console.log("bound"); }
    }
    bind(PrimitiveClassSyntax syntax, TypeHierarchyComponent? hierarchy = null,
        PrimitiveResolvedDeclarationContext? resolvedContext = null) {
        let type = UserClassSemanticType()
        let fields = BoundFieldUnit[]
        let parentFields = BoundFieldUnit[]
        let functions = BoundFunctionUnit[]
BLOCK
    }
    public static main() {
        let binder = Main()
        let syntax = PrimitiveClassSyntax(true)
        let context = PrimitiveResolvedDeclarationContext()
        let hierarchy = TypeHierarchyComponent()
        binder.bind(syntax, hierarchy, null)
        binder.bind(syntax, null, context)
        binder.bind(PrimitiveClassSyntax(false), hierarchy, context)
        binder.bind(syntax, hierarchy, context)
    }
}
'''


def trait_signature(source):
    return source[source.index('    bindTraitProperties(PrimitiveClassSyntax'):].split(' {', 1)[0] + ' {'


class TraitBindingGate(unittest.TestCase):
    check = test_guard_write.GuardWrite.check

    def test_gate(self):
        source = BINDER.read_text()
        signature = trait_signature(source)
        block = source.split('            functions.add(boundMethod)\n        }\n', 1)[1].split('        let metadata =', 1)[0]
        main = MAIN.replace('SIGNATURE', signature).replace('BLOCK', block)
        self.check(main, support=MODEL, expected='names\nnames\nbound\n')

    def test_each_parameter_loses_presence_across_names_call(self):
        source = BINDER.read_text()
        signature = trait_signature(source)
        for parameter, snapshot, end in [('resolvedContext', 'selected', 100), ('hierarchy', 'graph', 103)]:
            with self.subTest(snapshot=parameter):
                gate = '''        if (resolvedContext && hierarchy && syntax.implementedTypeNames().isNotEmpty) {
            bindTraitProperties(syntax, type, fields, functions, resolvedContext, hierarchy, parentFields)
        }'''
                block = f'        let {snapshot} = {parameter}\n' + gate.replace(parameter, snapshot)
                main = MAIN.replace('SIGNATURE', signature).replace('BLOCK', block)
                self.check(main, ('type.call-no-match', "No overload of 'bindTraitProperties'",
                                  (16, 13, 16, end), (102, 118)), support=MODEL)
