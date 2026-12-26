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


VISIBILITY_MODEL = '''package probe
class DeclarationIdentity { public construct(visible Int tag) {} }
class Owner { public construct(visible DeclarationIdentity declarationIdentity) {} }
class Signature { public construct(visible Owner? ownerType) {} }
class Syntax { public construct(visible Bool publicMethod) {} }
class Contract { public construct(visible Int tag) {} }
class Context {
    public interfaceFor(DeclarationIdentity identity) -> Contract? {
        external js { console.log('lookup', #{identity.tag}); }
        if (identity.tag == 0) return null
        return Contract(identity.tag)
    }
}
class Exception { public construct(String message) {} }
'''
VISIBILITY_MAIN = '''package probe
class Main {
    var Context? declarationContext
    touch() {}
    interfaceMember(Contract contract, Signature signature) -> Int => contract.tag
    requireOverrideVisibility(Int tag, Syntax syntax) { external js { console.log('check', #{tag}); } }
    bind(Syntax syntax, Signature[] signatures) {
        declarationContext = Context()
        for (signature in signatures) {
            touch()
BLOCK
        }
    }
    public static main() {
        let binder = Main()
        let found = Signature(Owner(DeclarationIdentity(17)))
        binder.bind(Syntax(true), [found])
        binder.bind(Syntax(false), [Signature(null), Signature(Owner(DeclarationIdentity(0))), found])
    }
}
'''


class TraitVisibility(unittest.TestCase):
    check = test_guard_write.GuardWrite.check

    def visibility_source(self):
        source = BINDER.read_text().split('                    if (!alpha) continue\n', 1)[1]
        block = source.split('                    let expected = alpha.apply', 1)[0]
        self.assertIn('interfaceFor(traitOwner.declarationIdentity)', block)
        return VISIBILITY_MAIN.replace('BLOCK', block)

    def test_visibility_lookup(self):
        self.check(self.visibility_source(), support=VISIBILITY_MODEL,
                   expected='lookup 0\nlookup 17\ncheck 17\n')

    def test_visibility_proofs(self):
        source = self.visibility_source()
        across_call = source.replace('let contract =', 'touch()\n                        let contract =')
        self.check(across_call, support=VISIBILITY_MODEL, expected='lookup 0\nlookup 17\ncheck 17\n')
        miss = ('type.call-no-match', "No overload of 'interfaceFor'")
        for invalid, error in [
            (across_call.replace('let context =', 'var context ='),
             (*miss, (17, 40, 17, 47), (109, 110))),
            (source.replace('if (!traitOwner) continue', ''),
             ('binding.unresolved-member', "Unknown member 'declarationIdentity'", (16, 61, 16, 91), (104, 107))),
            (source.replace('interfaceFor(traitOwner.declarationIdentity)', 'interfaceFor(traitOwner)'),
             (*miss, (16, 40, 16, 47), (106, 107))),
        ]:
            with self.subTest(error=error):
                self.check(invalid, error, support=VISIBILITY_MODEL)
