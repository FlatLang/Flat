"""Compile both declaration lookups with absent, foreign and matching owners."""
import re
import unittest

from test_array_signatures import BINDER
import test_guard_write

MODEL = '''package probe
class Type { public construct(visible String key) {} public value() -> String => key }
class Declaration { public construct(visible Int value) {} }
class Identity { public construct(visible Declaration declaration) {} }
class CallableSignature {
    public construct(visible Identity identity, visible Type? ownerType, visible Int id) {}
}
class Candidates {
    public construct(visible CallableSignature[] entries) {}
    public firstOrNull(test(CallableSignature candidate) -> Bool) -> CallableSignature? => null {
        for (entry in entries) {
            if (test(entry)) return entry
        }
    }
}
'''
MAIN = '''package probe
class Main {
    public lookup(Candidates constructors, Declaration methodIdentity, Type type) -> CallableSignature? {
        let identity = methodIdentity
        return LOOKUP
    }
    HELPER
    public static main() {
        let declaration = Declaration(1)
        let key = Identity(declaration)
        let owner = Type("app/A")
        let absent = CallableSignature(key, null, 1)
        let foreign = CallableSignature(key, Type("other/A"), 2)
        let different = CallableSignature(Identity(Declaration(2)), owner, 3)
        let first = CallableSignature(key, Type("app/A"), 4)
        let later = CallableSignature(key, owner, 5)
        let binder = Main()
        let hit = binder.lookup(Candidates([absent, foreign, different, first, later]), declaration, owner)
        let miss = binder.lookup(Candidates([absent, foreign, different]), declaration, owner)
        external js { console.log(#{hit} === #{first}, #{miss} === null); }
    }
}
'''


class CandidateOwner(unittest.TestCase):
    def test_declaration_lookup(self):
        source = BINDER.read_text()
        helper = re.search(r'^    (matchesOwner\(CallableSignature .*?\n    })', source, re.M | re.S)
        for name in ('existing', 'publishedSignature'):
            with self.subTest(name=name):
                lookup = re.search(
                    rf'(let methodKey = (?:methodIdentity|identity)\.value\s+)'
                    rf'let {name} = (constructors\.firstOrNull\(.*?\n +\))', source, re.S)
                self.assertIsNotNone(lookup)
                body = lookup[1] + 'return ' + lookup[2]
                main = MAIN.replace('return LOOKUP', body).replace('HELPER', helper[1] if helper else '')
                test_guard_write.GuardWrite.check(self, main, support=MODEL, expected='true true\n')

    def test_nullable_owner_reread_is_invalid(self):
        lookup = '''constructors.firstOrNull((candidate) =>
            candidate.identity.declaration.value == identity.value && candidate.ownerType && candidate.ownerType.value() == type.value()
        )'''
        test_guard_write.GuardWrite.check(self, MAIN.replace('LOOKUP', lookup).replace('HELPER', ''),
            ('type.call-no-match', "No overload of 'firstOrNull'", (5, 16, 7, 10)), support=MODEL)
