"""Cold-compile readiness and nullable fixture lookups in both source orders."""
import re
import unittest

from test_array_signatures import BINDER
import test_guard_write

PARTITION = BINDER.with_name('PrimitiveClassPartitionBinder.flat')
MODEL = '''package probe
class DeclarationIdentity { public construct(visible Int value) {} }
class Owner { public construct(visible DeclarationIdentity declarationIdentity) {} }
class CallableSignature {
    public construct(visible Owner? ownerType, visible Int name, visible Int id) {}
}
class Call {
    public construct(visible Int name) {}
    public argumentValues() -> Int => 1
}
class Signatures {
    public construct(visible CallableSignature[] entries) {}
    public filter(test(CallableSignature candidate) -> Bool) -> Int {
        var Int result = 0
        for (entry in entries) {
            if (test(entry)) result = result * 10 + entry.id
        }
        return result
    }
}
'''
MAIN = '''package probe
class Main {
    public scan(Signatures signatures, Call value, DeclarationIdentity ownerIdentity) -> Int {
        let candidates = FILTER
        return candidates
    }
    HELPER
    callbackArgumentShapeForReadiness(CallableSignature candidate, Int arguments) -> Bool {
        return candidate.id != 5
    }
    public static main() {
        let owner = Owner(DeclarationIdentity(2))
        let entries = [CallableSignature(null, 1, 1), CallableSignature(Owner(DeclarationIdentity(3)), 1, 2),
            CallableSignature(owner, 2, 3), CallableSignature(owner, 1, 4),
            CallableSignature(owner, 1, 5), CallableSignature(owner, 1, 6)]
        let result = Main().scan(Signatures(entries), Call(1), DeclarationIdentity(2))
        external js { console.log(#{result}); }
    }
}
'''
REREAD = '''signatures.filter((candidate) => candidate.ownerType &&
                candidate.name == value.name && candidate.ownerType.declarationIdentity.value == ownerIdentity.value &&
                callbackArgumentShapeForReadiness(candidate, value.argumentValues()))'''


class ScanGuards(unittest.TestCase):
    def test_readiness(self):
        source = PARTITION.read_text().split('let ownerIdentity = signatureContext ?')[-1]
        predicate = source.split('let candidates = ', 1)[1].split('\n            var Int argumentIndex', 1)[0]
        helper = re.search(r'^    (matchesReadinessOwner\(.*?\n    })', source, re.M | re.S)
        self.assertIsNotNone(helper)
        self.assertLess(predicate.index('candidate.name == value.name'), predicate.index('matchesReadinessOwner('))
        main = MAIN.replace('FILTER', predicate).replace('HELPER', helper[1])
        test_guard_write.GuardWrite.check(self, main, support=MODEL, expected='46\n')

    def test_reread(self):
        main = MAIN.replace('FILTER', REREAD).replace('HELPER', '')
        test_guard_write.GuardWrite.check(self, main,
            ('type.call-no-match', "No overload of 'filter'", (4, 26, 6, 86), (23, 66)), support=MODEL)

    def test_fixture(self):
        source = PARTITION.with_name('PrimitiveClassPartitionBinder_Test.flat').read_text()
        fixture = source.split('`forwarded calls keep their owner and overload across signature scans`', 1)[1]
        block = fixture.split('.typeUnits()\n', 1)[1].split('            let picks', 1)[0]
        main = '''package probe
class Main {
    public static scan(Units units) -> Int {
BLOCK        return read.statements().first
    }
    public static main() {
        let result = scan(Units(BoundType(Identity("Local"), Methods(Method("read")))))
        external js { console.log(#{result}); }
    }
}
'''.replace('BLOCK', block)
        check = test_guard_write.GuardWrite.check
        check(self, main, support=FIXTURE, expected='7\n')
        for name, method, span, tokens in (
            ('local', 'functionUnits', (5, 27, 5, 32), (35, 36)),
            ('read', 'statements', (8, 16, 8, 20), (66, 67)),
        ):
            with self.subTest(unguarded=name):
                unsafe = re.sub(rf'^ +if \(!{name}\) throw .*\n', '', main, flags=re.M)
                self.assertNotEqual(unsafe, main)
                check(self, unsafe, ('type.call-no-match', f"No overload of '{method}'", span, tokens),
                      support=FIXTURE)


FIXTURE = '''package probe
class Exception { public construct(String message) {} }
class Identity { public construct(visible String name) {} }
class Statements { public construct(visible Int first) {} }
class Method {
    public construct(visible String name) {}
    public statements() -> Statements => Statements(7)
}
class Methods {
    public construct(visible Method entry) {}
    public firstOrNull(test(Method item) -> Bool) -> Method? => test(entry) ? entry : null
}
class BoundType {
    public construct(visible Identity identity, visible Methods methods) {}
    public functionUnits() -> Methods => methods
}
class Units {
    public construct(visible BoundType entry) {}
    public firstOrNull(test(BoundType item) -> Bool) -> BoundType? => test(entry) ? entry : null
}
'''
