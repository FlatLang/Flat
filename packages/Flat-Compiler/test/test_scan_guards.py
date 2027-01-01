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
    def test_inherited_status_snapshots(self):
        source = PARTITION.with_name('PrimitiveClassPartitionBinder_Test.flat').read_text()
        fixture = source.split('`applied child reads nearest inherited properties before defaults`', 1)[1]
        block = fixture.split('.typeUnits()\n', 1)[1].split('        expect(value.expressionKind()', 1)[0]
        symbols = fixture.split('        let completed = ', 1)[1].split('        expect(storage.', 1)[0]
        model = FIXTURE.replace('visible Int first', 'visible BoundReturnStatement? first').replace(
            'Statements(7)', 'Statements(BoundReturnStatement(Payload(7)))').replace(
            'class BoundType {', '''class Payload { public construct(visible Int number) {} }
class BoundReturnStatement { public construct(visible Payload? value) {} }
class BoundType {
    public fieldUnits() -> Methods => Methods(Method("completed"))''')
        model = model.replace('-> BoundType? => test(entry) ? entry : null',
                              '-> BoundType? => test(entry) ? entry : BoundType(Identity("Base"), entry.methods)')
        main = '''package probe
class Main {
    public static scan(Units units) -> Int {
BLOCK        let completed = SYMBOLS        return value.number
    }
    public static main() {
        let result = scan(Units(BoundType(Identity("Use"), Methods(Method("status")))))
        external js { console.log(#{result}); }
    }
}
'''.replace('BLOCK', block).replace('SYMBOLS', symbols)
        test_guard_write.GuardWrite.check(self, main, support=model, expected='7\n')

        for name, error in (
            ('status', ('type.call-no-match', "No overload of 'statements'", (10, 25, 10, 31), (95, 96))),
            ('value', ('binding.unresolved-member', "Unknown member 'number'", (17, 16, 17, 28), (165, 168))),
        ):
            with self.subTest(unguarded=name):
                unsafe = re.sub(rf'^ +if \(!{name}\) throw .*\n', '', main, flags=re.M)
                self.assertNotEqual(unsafe, main)
                test_guard_write.GuardWrite.check(self, unsafe, error, support=model)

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

    def test_mixed_array_fixture(self):
        self.check_mixed_fixture('implicit mixed array retains the supplied prefix before interior defaults')

    def test_mixed_nullable_text_fixture(self):
        self.check_mixed_fixture('mixed named source text constructs storage before retaining nullable input')

    def check_mixed_fixture(self, title):
        source = PARTITION.with_name('PrimitiveCanonicalTextConversion_Test.flat').read_text()
        fixture = source.split(f'`{title}`', 1)[1]
        block = fixture.split('.typeUnits()\n', 1)[1].split('            Object initializer', 1)[0]
        main = '''package probe
class Main {
    public static scan(Units units) -> Int {
BLOCK        return method.statements().first
    }
    public static main() {
        let result = scan(Units(BoundType(Identity("Writer"), Methods(Method("run")))))
        external js { console.log(#{result}); }
    }
}
'''.replace('BLOCK', block)
        check = test_guard_write.GuardWrite.check
        check(self, main, support=FIXTURE, expected='7\n')
        for name, method, span, tokens in (
            ('writer', 'functionUnits', (5, 26, 5, 32), (35, 36)),
            ('method', 'statements', (7, 16, 7, 22), (62, 63)),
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

# Replay the two production scans with a nullable owner. A wrong-name owner
# throws if rendered; the second slot with the same origin must not win.
ARRAY_MODEL = '''package probe
class UserClassSemanticType {
    public construct(visible Int key) {}
    public value() -> Int {
        if (key == 9) { external js { throw new Error("unrelated owner rendered"); } }
        return key
    }
}
class Origin {
    public construct(visible Int snapshot, visible Int ordinal, visible Int startTokenIndex) {}
}
class Declaration { public construct(visible Int value, visible Origin syntaxIdentity) {} }
class Identity { public construct(visible Declaration declaration) {} }
class Member { public construct(visible Int name, visible Origin range) {} }
class Edge { public construct(visible UserClassSemanticType declarationType) {} }
class CallableSignature {
    public construct(visible UserClassSemanticType? ownerType, visible Int name, visible Identity identity) {}
}
class PrimitiveClassBinder {
    public static overrideSubstitution(CallableSignature inherited, CallableSignature candidate) -> Identity? => null
}
class Matches { public construct(visible Int count) {} }
class Signatures {
    public construct(visible CallableSignature[] entries) {}
    public firstOrNull(test(CallableSignature candidate) -> Bool) -> CallableSignature? => null {
        for (entry in entries) {
            if (test(entry)) return entry
        }
    }
    public filter(test(CallableSignature candidate) -> Bool) -> Matches {
        var Int hits = 0
        for (entry in entries) {
            if (test(entry)) hits++
        }
        return Matches(hits)
    }
}
'''
ARRAY_MAIN = '''package probe
class Main {
    HELPER
    public scan(Signatures signatures, Member member, Edge edge, UserClassSemanticType owner) -> Bool {
        let slot = SLOT
        if (!slot) return false
        let inherited = slot
        let matches = MATCHES
        STRICT
        return true
    }
    public static main() {
        let origin = Origin(1, 2, 2)
        let key = Identity(Declaration(1, origin))
        let parent = UserClassSemanticType(1)
        let owner = UserClassSemanticType(2)
        let absent = CallableSignature(null, 1, key)
        let other = CallableSignature(UserClassSemanticType(9), 2, key)
        let stale = CallableSignature(parent, 1, Identity(Declaration(3, Origin(1, 3, 3))))
        let first = CallableSignature(parent, 1, key)
        let later = CallableSignature(parent, 1, Identity(Declaration(2, origin)))
        let hit = CallableSignature(owner, 1, key)
        let member = Member(1, origin)
        let edge = Edge(parent)
        let binder = Main()
        let ok = binder.scan(Signatures([absent, other, stale, first, later, hit]), member, edge, owner)
        let noSlot = binder.scan(Signatures([other, hit]), member, edge, owner)
        let missing = binder.scan(Signatures([first, other]), member, edge, owner)
        let ambiguous = binder.scan(Signatures([hit, first, other, hit]), member, edge, owner)
        external js { console.log(#{ok}, #{noSlot}, #{missing}, #{ambiguous}); }
    }
}
'''


class ArrayContractGuards(unittest.TestCase):
    def test_array_member_scans(self):
        source = PARTITION.read_text()
        body = source.split('    arrayImplements(', 1)[1]
        slot = body.split('let slot = ', 1)[1].split('\n            if (!slot', 1)[0]
        matches = body.split('let matches = ', 1)[1].split('\n            if (matches.count', 1)[0]
        strict = body.split('let matches = ', 1)[1].split('\n            let implementation', 1)[0].splitlines()[-1].strip()
        helper = re.search(r'^    (matchesArrayOwner\(.*?\n    })', source, re.M | re.S)
        main = ARRAY_MAIN.replace('HELPER', helper[1] if helper else '').replace('SLOT', slot).replace('MATCHES', matches)
        main = main.replace('STRICT', strict)
        test_guard_write.GuardWrite.check(self, main, support=ARRAY_MODEL, expected='true false false false\n')


SCAN_MODEL = '''package probe
class Owner {
    public construct(visible String key) {}
    public value() -> String {
        external js { globalThis.renders++; }
        return key
    }
}
class Kind { public construct(visible String value) {} }
class Size { public construct(visible Int count, visible Bool isEmpty) {} }
class Call {
    public construct(visible String name) {}
    public argumentValues() -> Size {
        external js { globalThis.copies++; }
        return Size(1, false)
    }
    public namedArgumentValues() -> Size {
        external js { globalThis.copies++; }
        return Size(0, true)
    }
}
class CallableSignature {
    public construct(visible Owner? ownerType, visible Kind callableKind, visible String name,
        visible Size params, visible Int optionalParameterCount) {}
    public parameterTypes() -> Size => params
}
class Signatures {
    public construct(visible CallableSignature[] entries) {}
    public filter(test(CallableSignature candidate) -> Bool) -> Int {
        var Int hits = 0
        for (entry in entries) {
            if (test(entry)) hits++
        }
        return hits
    }
}
'''
SCAN_MAIN = '''package probe
class Main {
    HELPER
    public scan(Signatures entries) -> Int {
        let name = "x"
        let call = Call(name)
        let type = Owner("A")
        let declaration = type
        let constructors = entries
        let callables = entries
        return FILTER
    }
    public static main() {
        let binder = Main()
        let owner = Owner("A")
        let method = Kind("instance-method")
        let good = ARITY
        let other = CallableSignature(owner, method, "y", good, 0)
        let kind = CallableSignature(owner, Kind("function"), "x", good, 0)
        let foreign = CallableSignature(Owner("B"), method, "x", good, 0)
        let absent = CallableSignature(null, method, "x", good, 0)
        let wrong = CallableSignature(owner, method, "x", Size(2, false), 0)
        let hit = CallableSignature(owner, method, "x", good, 0)
        let optional = CallableSignature(owner, Kind("static-method"), "x", Size(2, false), 1)
        external js { globalThis.renders = 0; globalThis.copies = 0; }
        let unrelated = binder.scan(Signatures([other, kind]))
        external js { console.log(#{unrelated}, globalThis.renders); }
        let missing = binder.scan(Signatures([foreign, absent]))
        external js { console.log(#{missing}, globalThis.copies); globalThis.renders = 0; }
        let arity = binder.scan(Signatures([wrong]))
        external js { console.log(#{arity}, globalThis.renders); }
        let unique = binder.scan(Signatures([hit]))
        let ambiguous = binder.scan(Signatures([hit, hit]))
        let sibling = binder.scan(Signatures([optional]))
        external js { console.log(#{unique}, #{ambiguous}, #{sibling}); }
    }
}
'''


class OwnerScanGuards(unittest.TestCase):
    def test_await_same_owner(self):
        source = BINDER.read_text()
        body = source.split('\n    awaitSameOwnerExpression(', 1)[1]
        predicate = body.split('let candidates = ', 1)[1].split('\n            //', 1)[0]
        helper = re.search(r'^    (matchesOwner\(.*?\n    })', source, re.M | re.S)
        main = SCAN_MAIN.replace('HELPER', helper[1]).replace('FILTER', predicate)
        # Both argument accessors copy arrays: check ownership before arity.
        test_guard_write.GuardWrite.check(self, main.replace('ARITY', 'Size(1, false)'),
                                         support=SCAN_MODEL, expected='0 0\n0 0\n0 2\n1 2 1\n')

    def test_protocol_property(self):
        source = BINDER.with_name('PrimitiveControlStatementBinder.flat').read_text()
        body = source.split('\n    protocolProperty(', 1)[1]
        predicate = body.split('let candidates = ', 1)[1].split('.map(', 1)[0]
        main = SCAN_MAIN.replace('HELPER', '').replace('FILTER', predicate)
        test_guard_write.GuardWrite.check(self, main.replace('ARITY', 'Size(0, true)'),
                                         support=SCAN_MODEL, expected='0 0\n0 0\n0 0\n1 2 0\n')
