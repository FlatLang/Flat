"""Applied constructors must bind fresh positional literals against the declared slot."""
import unittest

import test_structured_returns

MODEL = '''package probe
class Class {}
class Node {}
class Other {}
class TokenPattern<reified T extends Node> {
    public token() -> Class => T.class
}
class Single<reified T extends Node> extends TokenPattern<T> {}
class Group<reified T extends Node> extends TokenPattern<T> {
    public construct(visible TokenPattern[] items, Bool repeat = false) {}
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let group = Group<Node>([Single<Node>(), Group<Node>([Single<Node>()], repeat: true)])
        let n = group.items.count
        let t = group.token()
        let c = Node.class
        external js { console.log(#{n}, #{t} === #{c}); }
    }
}
'''


class GroupContext(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check
    deps = dict(Model=MODEL, Array=(test_structured_returns.PACKAGE /
                                   'test-fixtures/field-array-literal/Array.flat').read_text())

    def test_positional(self):
        self.check(MAIN, self.deps, '2 true\n')

    def test_named(self):
        self.check(MAIN.replace('group = Group<Node>(', 'group = Group<Node>(items: '), self.deps, '2 true\n')

    def test_invalid_elements(self):
        for item, code, end, stop in [('Other()', 'type.array-element-conversion', 57, 30),
                                      ('null', 'type.array-element-conversion', 54, 28),
                                      ('Single()', 'binding.reified-argument', 58, 30),
                                      ('Single<Other>()', 'binding.class-bound', 65, 33)]:
            source = MAIN.replace('Group<Node>([Single<Node>()], repeat: true)', item)
            self.check(source, self.deps, error=(code, 4, 50, end, 27, stop))

    def test_other_slot_must_still_match(self):
        source = MAIN.replace('])\n        let n', '], 1)\n        let n')
        self.check(source, self.deps, error=('type.call-no-match', 4, 21, 98, 14, 49))

    def test_existing_array_is_invariant(self):
        source = MAIN.replace('let group', 'let items = [Single<Node>()]\n        let group')
        source = source.replace('[Single<Node>(), Group<Node>([Single<Node>()], repeat: true)]', 'items')
        self.check(source, self.deps, error=('type.call-no-match', 5, 21, 39, 25, 32))
