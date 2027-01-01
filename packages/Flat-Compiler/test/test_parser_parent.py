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
        visible Int parentNamed, visible Bool parentAfterBody, visible Int beforeParentValues, Int privateRange) {}
}
'''
MAIN = '''package probe
class Main {
    public range(Int start, Int end) -> Int => end - start
    public parse(Int beforeParent) -> PrimitiveConstructorSyntax {
        let start = 0
        let index = 3
        let parameters = 0
        let privateRange = range(0, 1)
        let body = Body()
        var PrimitiveCallSyntax? parentCall = null
        if (beforeParent >= 0) parentCall = PrimitiveCallSyntax()
BLOCK
        return PrimitiveConstructorSyntax(0, 0, body.count, 0, 0, false, 0, privateRange)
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
        source = PARSER.read_text()
        method = source.index('\n    parseConstructor(')
        end = source.index('\n    }', method)
        start = source.index('        let parent = parentCall\n', method, end)
        fallback = source.index('\n        return PrimitiveConstructorSyntax(', start, end)
        block = source[start:fallback]
        self.check(MAIN.replace('BLOCK', block), dict(Model=MODEL), '3 2 1 1 true 2 7 9\n')

    def test_nullable_implemented_argument(self):
        iterator = 'package probe\ntrait<E> { visible E stepNext }\n'
        direct = '''package probe
class implements Iterator<Int?> {
    override visible Int? stepNext => null
}
'''
        named = '''package probe
class Named implements Iterator<Int?> {
    override visible Int? stepNext => 42
}
'''
        main = '''package probe
class Main {
    public static main() {
        let Iterator<Int?> a = Direct()
        let Iterator<Int?> b = Named()
        let Int? missing = a.stepNext
        let Int? present = b.stepNext
        external js { console.log(#{missing} === null, #{present}); }
    }
}
'''
        self.check(main, dict(Iterator=iterator, Direct=direct, Named=named), 'true 42\n')
        self.check(named.replace('Int? stepNext => 42', 'Bool? stepNext => false') + main.split('\n', 1)[1],
                   dict(Iterator=iterator, Direct=direct), error=('type.interface-result', 3, 5, 45, 11, 18))

    def test_nullable_extended_argument(self):
        main = '''package probe
class Main {
    public static main() {
        let a = Direct().read(null)
        let b = Named().read(42)
        external js { console.log(#{a} === null, #{b}); }
    }
}
'''
        self.check(main, dict(Base='package probe\nclass Base<T> { public read(T item) -> T { return item } }\n',
                              Direct='package probe\nclass extends Base<Int?> {}\n',
                              Named='package probe\nclass Named extends Base<Int?> {}\n'), 'true 42\n')
