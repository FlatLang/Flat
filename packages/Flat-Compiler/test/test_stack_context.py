"""Only receiver-preserving chains carry the named slot to a fresh constructor."""
import unittest

import test_structured_returns

MODEL = '''package probe
class ParserBase {}
class FileParser extends ParserBase {}
class ClassParser extends ParserBase {}
class Other {}
class Stack<E> {
    visible Int count
    public construct() { external js { console.log('new'); } }
    public push(E item) -> E {
        count++
        external js { console.log('push'); }
        return item
    }
}
data class ParseContext {
    visible ParserBase current
    visible Stack<ParserBase> parserStack
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let context = ParseContext(parserStack: Stack():push(FileParser()):push(ClassParser()), current: ClassParser())
        let n = context.parserStack.count
        external js { console.log(#{n}); }
    }
}
'''


class StackContext(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check

    def test_chain(self):
        self.check(MAIN, dict(Model=MODEL), 'new\npush\npush\n2\n')

    def test_explicit(self):
        self.check(MAIN.replace('Stack()', 'Stack<ParserBase>()'), dict(Model=MODEL), 'new\npush\npush\n2\n')

    def test_bare(self):
        self.check(MAIN.replace(':push(FileParser()):push(ClassParser())', ''), dict(Model=MODEL), 'new\n0\n')

    def test_rejections(self):
        chain = 'Stack():push(FileParser()):push(ClassParser())'
        for expression in ('Stack():push(Other())', 'Stack():push(null)', 'Stack().push(FileParser())'):
            self.check(MAIN.replace(chain, expression), dict(Model=MODEL),
                       error=('type.call-no-match', 4, 49, 56, 18, 21))
        self.check(MAIN.replace(chain, 'Stack<FileParser>():push(FileParser())'), dict(Model=MODEL),
                   error=('type.call-no-match', 4, 23, 112, 14, 38))
        existing = MAIN.replace('let context', 'let items = Stack<FileParser>()\n        let context')
        self.check(existing.replace(chain, 'items'), dict(Model=MODEL),
                   error=('type.call-no-match', 5, 23, 79, 23, 35))
