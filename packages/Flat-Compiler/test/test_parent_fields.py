"""Compile the inherited-field substitution guard across an effectful getter."""
import unittest

from test_array_signatures import BINDER
import test_guard_write

MODEL = '''package probe
class GenericDeclaration { public genericParameters() -> Int => 40 }
class GenericInstanceSemanticType { public typeArguments() -> Int => 2 }
class GenericSubstitution { public construct(visible Int parameters, visible Int arguments) {} }
class Fields { visible Bool isNotEmpty => true }
'''
MAIN = '''package probe
class Main {
    public static bind(GenericInstanceSemanticType? instance, GenericDeclaration? declaration) -> Int {
        let inheritedFields = Fields()
        var GenericInstanceSemanticType? parentInstance = instance
        var GenericDeclaration? parentDeclaration = declaration
GUARD
            return storage.parameters + storage.arguments
        }
        return 0
    }
    public static main() {
        let instance = GenericInstanceSemanticType()
        let declaration = GenericDeclaration()
        let both = bind(instance, declaration)
        let missingInstance = bind(null, declaration)
        let missingDeclaration = bind(instance, null)
        external js { console.log(#{both}, #{missingInstance}, #{missingDeclaration}); }
    }
}
'''


class ParentFields(unittest.TestCase):
    def test_storage(self):
        source = BINDER.read_text()
        guard = source.split('var BoundFieldUnit[] parentFields = inheritedFields\n', 1)[1].split('            parentFields = inheritedFields.map', 1)[0]
        test_guard_write.GuardWrite.check(self, MAIN.replace('GUARD', guard.rstrip()),
                                         support=MODEL, expected='42 0 0\n')

    def test_child_uses_substituted_storage(self):
        base = '''package probe
class Base<T> {
    visible var T item
    public construct() { external js { console.log("parent"); } }
}
'''
        child = '''package probe
class Child extends Base<Int> {
    public read() -> Int { item = 42; return item }
}
class Main {
    public static main() {
        let child = Child()
        let result = child.read()
        external js { console.log(#{result}); }
    }
}
'''
        test_guard_write.GuardWrite.check(self, child, support=base, expected='parent\n42\n')
        test_guard_write.GuardWrite.check(self, child.replace('item = 42', 'item = false'),
            ('binding.field-assignment-type', "Field assignment type mismatch for 'item'",
             (3, 35, 3, 40), (19, 20)), support=base)

    def test_mutable_proofs_expire(self):
        guard = '''        if (parentInstance && parentDeclaration && inheritedFields.isNotEmpty) {
            let storage = GenericSubstitution(parentDeclaration.genericParameters(), parentInstance.typeArguments())'''
        test_guard_write.GuardWrite.check(self, MAIN.replace('GUARD', guard),
            ('type.call-no-match', "No overload of 'genericParameters'", (8, 47, 8, 64), (54, 55)), support=MODEL)
