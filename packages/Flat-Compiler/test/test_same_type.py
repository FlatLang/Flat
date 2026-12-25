"""Run the parser's recursive overlay comparison with distinct reference objects."""
import unittest

import test_parent_reference
import test_structured_returns

MODEL = '''package probe
class Arguments {
    public construct(visible Int count, visible PrimitiveTypeReferenceSyntax item) {}
    this[Int index] -> PrimitiveTypeReferenceSyntax {
        get { return item }
        set { item = value }
    }
}
class PrimitiveTypeReferenceSyntax {
    public construct(visible String name, visible Int arrayDimensions = 0, visible Bool nullableType = false,
        visible PrimitiveTypeReferenceSyntax? nested = null) {}
    public typeArguments() -> Arguments {
        let child = nested
        if (child == null) return Arguments(0, this)
        return Arguments(1, child)
    }
}
'''
MAIN = '''package probe
class Main {
    METHOD
    public static main() {
        let parser = Main()
        let a = PrimitiveTypeReferenceSyntax("T", 1, true)
        let b = PrimitiveTypeReferenceSyntax("T", 1, true)
        let x = PrimitiveTypeReferenceSyntax("Box", 0, false, a)
        let y = PrimitiveTypeReferenceSyntax("Box", 0, false, b)
        let z = PrimitiveTypeReferenceSyntax("Box", 0, false, PrimitiveTypeReferenceSyntax("U", 1, true))
        let empty = parser.sameType(null, null)
        let left = parser.sameType(null, a)
        let right = parser.sameType(a, null)
        let equal = parser.sameType(x, y)
        let name = parser.sameType(x, z)
        let rank = parser.sameType(a, PrimitiveTypeReferenceSyntax("T", 2, true))
        let optional = parser.sameType(a, PrimitiveTypeReferenceSyntax("T", 1, false))
        let arity = parser.sameType(x, PrimitiveTypeReferenceSyntax("Box"))
        external js { console.log(#{empty}, #{left}, #{right}, #{equal}, #{name}, #{rank}, #{optional}, #{arity}); }
    }
}
'''


class SameType(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check

    def test_recursive_comparison(self):
        syntax = test_parent_reference.SYNTAX.read_text()
        method = syntax[syntax.index('    sameType('):].split('\n    }', 1)[0] + '\n    }'
        self.check(MAIN.replace('METHOD', method), dict(Model=MODEL),
                   'true false false true false false false false\n')
