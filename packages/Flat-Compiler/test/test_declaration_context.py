"""A reusable class binder must be able to clear its optional declaration scope."""
from pathlib import Path
import unittest

import test_guard_write

BINDER = (Path(__file__).resolve().parents[2] /
          'Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveClassBinder.flat')
CONTEXT = 'package probe\nclass PrimitiveResolvedDeclarationContext {}\n'
MAIN = '''package probe
class Main {
    FIELD
    public bind(PARAMETER) -> PrimitiveResolvedDeclarationContext? {
        STORE
        return declarationContext
    }
    public static main() {
        let binder = Main()
        let context = PrimitiveResolvedDeclarationContext()
        let first = binder.bind(context)
        let cleared = binder.bind()
        external js { console.log(#{first} === #{context}, #{cleared} === null); }
    }
}
'''


PARENT_SUPPORT = '''package probe
import flat/String
class Context {
    public resolve(String name, String range) -> Entry { return Entry(name, range) }
}
class Entry { public construct(visible String name, visible String id) {} visible String value => id }
class Syntax { public construct(visible String parentName, visible String range) {} }
'''
PARENT = '''package probe
import flat/String
class Main {
    var Context? declarationContext
    public check(Entry declaration, Syntax syntax, Context? resolvedContext = null) -> Bool {
        declarationContext = resolvedContext
        let parentName = syntax.parentName
        if (declaration) {
PARENT_CHECK
            return false
        }
        }
        return true
    }
    public static main() {
        let context = Context()
        let declaration = Entry("a", "y")
        let hit = Main().check(declaration, Syntax("b", "y"), context)
        let miss = Main().check(declaration, Syntax("a", "z"), context)
        let plain = Main().check(declaration, Syntax("a", "z"), null)
        let wrong = Main().check(declaration, Syntax("b", "y"), null)
        external js { console.log(#{hit}, #{miss}, #{plain}, #{wrong}); }
    }
}
'''
TEXT = ('String.flat', 'package flat\nclass String { public construct(visible native String text) {} '
        'public equals(String other) -> Bool => text == other.text }\n')


class DeclarationContext(unittest.TestCase):
    def test_implicit_array_snapshots(self):
        binder = BINDER.read_text()
        miss = binder.split('resolveChecked(value.name, instanceCandidates,', 1)[1]
        guards, diagnostic = miss.split('CallCheckResult[], value.range)', 1)[1].split(
            'throw PrimitiveContextBindingException(BindingDiagnostic(', 1)
        fields = diagnostic.split(', SyntaxIslandIdentity(', 1)[0]
        helper = binder.split('    scalarArrayForwarder(', 1)[1].split('    acceptsArrayLiterals(', 1)[0]
        checks = helper.split('candidate.parameterTypes().count != 1) return false', 1)[1].split('let slot =', 1)[0]
        owner = helper.split('!matchesOwner(sibling, ', 1)[1].split(')) continue', 1)[0]
        context = helper.split('declarationIdentity\n', 1)[1].split('return false', 1)[0].split('}', 1)[0]
        field, = (line for line in binder.splitlines() if line.endswith(' declarationContext')
                  and 'var PrimitiveResolvedDeclarationContext' in line)
        support = '''package probe
class Exception { public construct(String message) {} }
class TypeDiagnostic { public construct(visible Int code, visible Int message) {} }
class OverloadResolution { public construct(visible TypeDiagnostic? diagnostic) {} }
class UserClassSemanticType { public value() -> Int { return 42 } }
class CallableSignature { public construct(visible UserClassSemanticType? ownerType) {} }
class PrimitiveResolvedDeclarationContext {
    public isArrayDeclaration(Int declaration) -> Bool { return declaration == 42 }
}
'''
        main = '''package probe
class Main {
FIELD
    public sum(Int code, Int message) -> Int { return code + message }
    public report(OverloadResolution rejected) -> Int {
        GUARDS
        return sum(FIELDS)
    }
    public check(CallableSignature candidate, PrimitiveResolvedDeclarationContext? scope) -> Bool {
        declarationContext = scope
        CHECKS
        let declaration = OWNER
        declarationContext = null
        CONTEXT
        return false
    }
    public static main() {
        let binder = Main()
        let result = binder.report(OverloadResolution(TypeDiagnostic(40, 2)))
        let candidate = CallableSignature(UserClassSemanticType())
        let scope = PrimitiveResolvedDeclarationContext()
        let hit = binder.check(candidate, scope)
        let missingOwner = binder.check(CallableSignature(null), scope)
        let missingContext = binder.check(candidate, null)
        external js { console.log(#{result}, #{hit}, #{missingOwner}, #{missingContext}); }
    }
}
'''.replace('FIELD\n', field + '\n').replace('GUARDS', guards).replace('FIELDS', fields)
        main = main.replace('CHECKS', checks).replace('OWNER', owner).replace('CONTEXT', context)
        test_guard_write.GuardWrite.check(self, main, support=support, expected='42 true false false\n')
    def test_reset(self):
        lines = BINDER.read_text().splitlines()
        field, = (s.strip() for s in lines if s.strip().startswith('var PrimitiveResolvedDeclarationContext')
                  and s.endswith(' declarationContext'))
        parameter, = (s.strip() for s in lines if s.strip().endswith(' resolvedContext = null'))
        store, = (s.strip() for s in lines if s.strip() == 'declarationContext = resolvedContext')
        source = MAIN.replace('PARAMETER', parameter).replace('STORE', store)
        test_guard_write.GuardWrite.check(self, source.replace('FIELD', field), support=CONTEXT,
                                         expected='true true\n')
        required = source.replace('FIELD', 'var PrimitiveResolvedDeclarationContext declarationContext')
        test_guard_write.GuardWrite.check(self, required,
            ('binding.field-assignment-type', "Field assignment type mismatch for 'declarationContext'",
             (5, 30, 5, 45), (23, 24)), support=CONTEXT)

    def test_parent_identity_after_getter(self):
        # DeclarationIdentity.value is a getter. Reading it can invalidate a parameter proof.
        binder = BINDER.read_text()
        start = binder.index('\n', binder.index('let declaration = parentType.declarationIdentity')) + 1
        check = binder[start:binder.index(' {\n', start) + 2]
        test_guard_write.GuardWrite.check(self, PARENT.replace('PARENT_CHECK', check),
                                         support=PARENT_SUPPORT, extra=[TEXT], expected='true false true false\n')
        unsafe = ('        if (resolvedContext ? declaration.value != resolvedContext.resolve(parentName, syntax.range).value :\n'
                  '                declaration.name != parentName) {')
        test_guard_write.GuardWrite.check(self, PARENT.replace('PARENT_CHECK', unsafe),
            ('type.call-no-match', "No overload of 'resolve'", (9, 52, 9, 67), (53, 54)),
            support=PARENT_SUPPORT, extra=[TEXT])

    def test_optional_hierarchy(self):
        lines = BINDER.read_text().splitlines()
        field, = (s.strip() for s in lines if s.strip().startswith('var TypeHierarchyComponent')
                  and s.endswith(' typeHierarchy'))
        source = MAIN.replace('PrimitiveResolvedDeclarationContext', 'TypeHierarchyComponent')
        source = source.replace('declarationContext', 'typeHierarchy').replace('FIELD', field)
        source = source.replace('PARAMETER', 'TypeHierarchyComponent? hierarchy = null')
        source = source.replace('STORE', 'typeHierarchy = hierarchy')
        test_guard_write.GuardWrite.check(self, source, support='package probe\nclass TypeHierarchyComponent {}\n',
                                         expected='true true\n')

    def test_applied_candidates_accept_optional_hierarchy(self):
        binder = BINDER.read_text()
        start = binder.index('TypeHierarchyComponent', binder.index('public static appliedInstanceCandidates('))
        params = binder[start:binder.index(') -> CallableSignature[]', start)]
        guard = binder[binder.index('        let component = hierarchy', start):binder.index('        let result = CallableSignature[]', start)]
        support = '''package probe
class TypeHierarchyComponent { public value() -> Int { return 42 } }
class PrimitiveInstanceLookup {}
class SourceRange { public construct(visible Int startTokenIndex) {} }
'''
        main = '''package probe
class Main {
    var TypeHierarchyComponent? typeHierarchy
    public static appliedInstanceCandidates(PARAMS) -> Int {
GUARD        let scratch = SourceRange(0)
        return component.value()
    }
    public bind(TypeHierarchyComponent? input) -> Int {
        typeHierarchy = input
        return Main.appliedInstanceCandidates(typeHierarchy, null, SourceRange(1))
    }
    public static main() {
        let binder = Main()
        let hit = binder.bind(TypeHierarchyComponent())
        let miss = binder.bind(null)
        external js { console.log(#{hit}, #{miss}); }
    }
}
'''.replace('PARAMS', params).replace('GUARD', guard.replace('return own', 'return 0'))
        test_guard_write.GuardWrite.check(self, main, support=support, expected='42 0\n')
        required = main.replace('TypeHierarchyComponent? hierarchy', 'TypeHierarchyComponent hierarchy')
        test_guard_write.GuardWrite.check(self, required,
            ('type.call-no-match', "No overload of 'appliedInstanceCandidates'", (13, 16, 13, 83), (70, 83)),
            support=support)

    def test_selected_constructor_after_owner_call(self):
        support = '''package probe
class Owner { public value() -> Int { return 2 } }
class Identity { public construct(visible Int value) {} }
class Signature { public construct(visible Identity identity) {} }
'''
        source = '''package probe
class Main {
    public static choose(Signature? parentConstructor) -> Int {
        let parentType = Owner()
GUARD
            let ownerValue = parentType.value()
IDENTITY
            return selectedIdentity + ownerValue
        }
        return 0
    }
    public static main() {
        let hit = choose(Signature(Identity(40)))
        let miss = choose(null)
        external js { console.log(#{hit}, #{miss}); }
    }
}
'''
        binder = BINDER.read_text()
        start = binder.index('\n', binder.index('let parentType = parentConstructor?.ownerType')) + 1
        guard = binder[start:binder.index(' {\n', start) + 2]
        owner_call = binder.index('let ownerValue = parentType.value()', start)
        candidates = binder.index('for (candidate in availableConstructors)', owner_call)
        identity, = (line for line in binder[owner_call:candidates].splitlines() if 'let selectedIdentity =' in line)
        test_guard_write.GuardWrite.check(self, source.replace('GUARD', guard).replace('IDENTITY', identity),
                                          support=support, expected='42 0\n')
        mutable = source.replace('GUARD', '        var Signature? selected = parentConstructor\n        if (selected) {')
        mutable = mutable.replace('IDENTITY', '            let selectedIdentity = selected.identity.value')
        test_guard_write.GuardWrite.check(self, mutable,
            ('binding.unresolved-member', "Unknown member 'identity'", (8, 36, 8, 53)), support=support)
