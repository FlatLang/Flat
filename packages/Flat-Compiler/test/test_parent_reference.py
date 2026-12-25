"""Compile the parent reference guard from the actual class syntax constructor."""
import unittest

import test_structured_returns

SYNTAX = test_structured_returns.PACKAGE.parent / 'Flat-Parser/src/flat/parser/flat/PrimitiveClassSyntax.flat'
MODEL = '''package probe
class Reference {
    public construct(visible String name, visible Int arrayDimensions, visible Bool nullableType) {}
}
'''
MAIN = '''package probe
class Checked {
    visible Bool invalid
    public construct(visible Reference? parentType, String parentName) {
SETUP
        if (CONDITION) invalid = true
    }
}
class Main {
    public static main() {
        let absent = Checked(null, "Parent").invalid
        let valid = Checked(Reference("Parent", 0, false), "Parent").invalid
        let wrong = Checked(Reference("Other", 0, false), "Parent").invalid
        let array = Checked(Reference("Parent", 1, false), "Parent").invalid
        let optional = Checked(Reference("Parent", 0, true), "Parent").invalid
        external js { console.log(#{absent}, #{valid}, #{wrong}, #{array}, #{optional}); }
    }
}
'''


class ParentReference(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check

    def test_constructor_guard(self):
        body = SYNTAX.read_text().split('visible Bool dataClass = false\n    ) {', 1)[1]
        setup = body.split('        if (!range', 1)[0]
        guard = body.split('constructorValues.any({ !_ }) ||', 1)[1].split(') {', 1)[0].strip()
        self.check(MAIN.replace('SETUP', setup).replace('CONDITION', guard), dict(Model=MODEL),
                   'false false true true true\n')
