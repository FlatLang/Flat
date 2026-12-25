"""The switch grammar must supply a runtime token independently of parser inputs."""
import unittest

import test_structured_returns

PATTERNS = test_structured_returns.PACKAGE.parent / 'Flat-Parser/src/flat/parser/flat/Patterns.flat'
MODEL = '''package probe
class Class {}
class Node {}
class Leaf extends Node {}
class Other {}
class ParserBase {}
class LocalScopeParser {
    visible ParserBase[] valueParsers = ParserBase[]
}
class TokenPattern<reified NodeType extends Node> {
    public getNodeType() -> Class => NodeType.class
}
class NodeTokenPattern<reified NodeType extends Node> extends TokenPattern<NodeType> {
    public construct(visible ParserBase[] parsers) {}
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let first = CONSTRUCTION
        let second = NodeTokenPattern<Leaf>(LocalScopeParser().valueParsers)
        let a = first.getNodeType()
        let b = second.getNodeType()
        let c = Node.class
        let d = Leaf.class
        external js { console.log(#{a} === #{c}, #{b} === #{d}, #{a} !== #{b}); }
    }
}
'''


class PatternDescriptor(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check
    deps = dict(Model=MODEL, Array=(test_structured_returns.PACKAGE /
                                  'test-fixtures/field-array-literal/Array.flat').read_text())

    def test_switch_receiver(self):
        expression, = [line.strip().removesuffix(',') for line in PATTERNS.read_text().splitlines()
                       if 'LocalScopeParser().valueParsers' in line]
        self.check(MAIN.replace('CONSTRUCTION', expression), self.deps, 'true true true\n')

    def test_missing_and_unrelated(self):
        for argument, code, end, stop in [('', 'binding.reified-argument', 70, 22),
                                          ('<Other>', 'binding.class-bound', 77, 25)]:
            expression = f'NodeTokenPattern{argument}(LocalScopeParser().valueParsers)'
            self.check(MAIN.replace('CONSTRUCTION', expression), self.deps,
                       error=(code, 4, 21, end, 14, stop))
