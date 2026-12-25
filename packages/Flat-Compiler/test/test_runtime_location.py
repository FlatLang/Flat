"""Compile the binder's location branch after a call with an optional context."""
import unittest

import test_native_scope as harness

BINDER = harness.WRITER.parents[6] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveClassBinder.flat'
MODEL = '''package probe
class DeclarationIdentity { public construct(visible String qualified) {} }
class PrimitiveResolvedDeclarationContext {
    public qualifiedName(DeclarationIdentity identity) -> String { return identity.qualified }
}
class Syntax { visible String name => "Table" }
class BoundMetadataUnit { public construct(visible String kind, visible String name, visible String value) {} }
class Binder {
    public finish() -> Syntax { return Syntax() }
    public bind(DeclarationIdentity typeIdentity, PrimitiveResolvedDeclarationContext? resolvedContext = null) -> BoundMetadataUnit[] {
        let syntax = finish()
BODY
        return metadata
    }
}
'''
MAIN = '''package probe
class Main { public static main() {
    let identity = DeclarationIdentity("probe/data/Table")
    let binder = Binder()
    let found = binder.bind(identity, PrimitiveResolvedDeclarationContext())
    let missing = binder.bind(identity)
    let entry = found[0]
    let absent = missing.count
    external { console.log(#{entry.kind}, #{entry.name}, #{entry.value}, #{absent}); }
} }
'''


class RuntimeLocation(unittest.TestCase):
    check = harness.NativeScope.check

    def test_location(self):
        source = BINDER.read_text()
        start = source.index('        let metadata = BoundMetadataUnit[]')
        branch = source[start:source.index('        for (parameter in classParameters)', start)]
        self.check(MODEL.replace('BODY', branch), 'location Table probe/data/Table 0\n', main_source=MAIN)
        unchecked = '''        let metadata = BoundMetadataUnit[]
        metadata.add(BoundMetadataUnit("location", syntax.name, resolvedContext.qualifiedName(typeIdentity)))'''
        self.check(MODEL.replace('BODY', unchecked), None, "No overload of 'qualifiedName'", main_source=MAIN)
