"""Compile the actual parent-edge publication block with scalar effect counts."""
import unittest

import test_structured_returns

PARSER = test_structured_returns.PACKAGE.parent / 'Flat-Parser/src/flat/parser/flat/PrimitiveClassParser.flat'
MODEL = '''package probe
class PrimitiveCallSyntax {
    public argumentValues() -> Int => 7
    public namedArgumentValues() -> Int => 9
}
class Body {
    visible Int count = 3
    public take(Int n) -> Int => n
    public skip(Int n) -> Int => count - n
}
class PrimitiveConstructorSyntax {
    public construct(Int span, Int parameters, visible Int effects, visible Int args,
        visible Int parentNamed, visible Bool parentAfterBody, visible Int beforeParentValues) {}
}
'''
MAIN = '''package probe
class Main {
    public range(Int start, Int end) -> Int => end - start
    public parse(Int beforeParent) -> PrimitiveConstructorSyntax {
        let start = 0
        let index = 3
        let parameters = 0
        let body = Body()
        var PrimitiveCallSyntax? parentCall = null
        if (beforeParent >= 0) parentCall = PrimitiveCallSyntax()
BLOCK
        return PrimitiveConstructorSyntax(0, 0, body.count, 0, 0, false, 0)
    }
    public static main() {
        let parser = Main()
        let none = parser.parse(-1)
        let first = parser.parse(0)
        let middle = parser.parse(1)
        let last = parser.parse(2)
        let a = none.effects
        let b = first.effects
        let c = middle.beforeParentValues
        let d = middle.effects
        let e = last.parentAfterBody
        let f = last.effects
        let g = last.args
        let h = last.parentNamed
        external js { console.log(#{a}, #{b}, #{c}, #{d}, #{e}, #{f}, #{g}, #{h}); }
    }
}
'''


class ParserParent(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check

    def test_publish_parent(self):
        block = PARSER.read_text().split('            parentCall = call\n        }\n', 1)[1].split(
            '        return PrimitiveConstructorSyntax(range(start, index), parameters, body)', 1)[0]
        self.check(MAIN.replace('BLOCK', block), dict(Model=MODEL), '3 2 1 1 true 2 7 9\n')
