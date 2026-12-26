"""Compile the accessor builder against the production callable constructor slots."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_array_signatures import BINDER
from test_constructor_text import CLI

STRING = '''package flat
class String {
    public construct(visible native String text) {}
    public equals(String other) -> Bool {
        var Bool same = false
        external { #{same} = #{text} === #{other.text}; }
        return same
    }
}
'''
MODEL = '''package probe
class Exception { public construct(String message) {} }
class SemanticType { public construct(visible Int tag) {} }
class SpecialSemanticType extends SemanticType { public construct(Int id) { super(id) } }
class SemanticTypes {
    public static unitType() => SpecialSemanticType(0)
    public static unknownType() => SpecialSemanticType(-1)
}
class UserClassSemanticType {}
class GenericParameterSemanticType {}
class GenericInstanceSemanticType {}
class GenericDeclaration { public construct(DeclarationIdentity id, GenericParameterSemanticType[] parameters, UserClassSemanticType type) {} }
class CallableKind { public construct(String kind) {} }
class SymbolIdentity { public construct(DeclarationIdentity id, String kind) {} }
class SyntaxIslandIdentity { public construct(Int snapshot, String kind, Int ordinal) {} }
class DeclarationIdentity { public construct(SyntaxIslandIdentity syntax, String kind, String name) {} }
class Parameter {
    visible String? typeName => "index"
    REQUIRED
    visible SourceRange range => SourceRange()
}
class SourceRange {
    visible Int snapshot => 1
    visible Int startTokenIndex => 2
}
class PrimitiveArrayOverrideSyntax {
    public construct(visible Parameter? setterParameter = null) {}
    visible Parameter indexParameter => Parameter()
    visible SourceRange range => SourceRange()
    visible String elementTypeName => "element"
}
class CallableSignature {
    visible Int count
    visible Int lastTag
    public construct(SLOTS) {
        count = parameterTypes.count
        lastTag = parameterTypes[parameterTypes.count - 1].tag
    }
}
class Binder {
    public construct(visible GenericParameterSemanticType[] classParameters) {}
    public RESOLVE {
        if (nativeArrayStorage || nativeScalarStorage) return SemanticType(-2)
        if (memberRange) return SemanticType(8)
        return SemanticType(7)
    }
    public METHOD
}
'''
MAIN = '''package probe
class Main { public static main() {
    let syntax = PrimitiveArrayOverrideSyntax()
    let owner = UserClassSemanticType()
    let id = DeclarationIdentity(SyntaxIslandIdentity(1, "class", 1), "class", "Box")
    let getter = Binder(GenericParameterSemanticType[]).accessorSignature(syntax, id, owner, false)
    let setter = Binder([GenericParameterSemanticType()]).accessorSignature(syntax, id, owner, true, SemanticType(9))
    let explicit = Binder(GenericParameterSemanticType[]).accessorSignature(PrimitiveArrayOverrideSyntax(Parameter()), id, owner, true)
    let plain = getter.ownerGenericDeclaration == null
    let generic = setter.ownerGenericDeclaration != null
    external { console.log(#{getter.name.text}, #{getter.count}, #{getter.returnType.tag}, #{plain}, #{setter.name.text}, #{setter.count}, #{setter.lastTag}, #{setter.returnType.tag}, #{generic}, #{explicit.lastTag}); }
} }
'''


def model():
    signature = BINDER.parents[6] / 'Flat-Type-System/src/flat/semantic/types/CallableSignature.flat'
    slots = signature.read_text().split('public construct(', 1)[1].split(') {', 1)[0]
    method = BINDER.read_text().split('    accessorSignature(PrimitiveArrayOverrideSyntax', 1)[1].split('\n    }', 1)[0]
    method = method.replace('classParameters.isNotEmpty', 'classParameters.count > 0')
    parameter = BINDER.parents[6] / 'Flat-Parser/src/flat/parser/flat/PrimitiveFunctionParameterSyntax.flat'
    required = parameter.read_text().split('    public requiredTypeName()', 1)[1].split('\n    }', 1)[0]
    resolve = BINDER.read_text().split('    typeOf(String name,', 1)[1].split(' {', 1)[0]
    return (MODEL.replace('SLOTS', slots)
            .replace('REQUIRED', 'public requiredTypeName()' + required + '\n    }')
            .replace('RESOLVE', 'typeOf(String name,' + resolve)
            .replace('METHOD', 'accessorSignature(PrimitiveArrayOverrideSyntax' + method + '\n    }'))


class AccessorSignature(unittest.TestCase):
    def test_build(self):
        self.check(model())

    def test_strict_slots(self):
        for original, invalid in [('let String name = setter', 'let name = setter'),
                                  ('ownerGenericDeclaration: ownerGenerics', 'ownerGenericDeclaration: type')]:
            with self.subTest(slot=invalid):
                self.assertIn(original, model())
                self.check(model().replace(original, invalid), reject=True)

    def test_member_slots(self):
        original = 'memberRange: input.range'
        for invalid in ['memberRange: input', 'memberRang: input.range', 'name: input.requiredTypeName()']:
            with self.subTest(invalid=invalid):
                self.assertIn(original, model())
                self.check(model().replace(original, invalid), reject=True, target='typeOf')

    def test_supplied_once_in_source_order(self):
        source = model().replace('    public typeOf(', '''    mark(String value) -> String {
        external js { console.log('name'); }
        return value
    }
    site(SourceRange value) -> SourceRange {
        external js { console.log('range'); }
        return value
    }
    public typeOf(''').replace('typeOf(input.requiredTypeName(), memberRange: input.range)',
                            'typeOf(mark(input.requiredTypeName()), memberRange: site(input.range))')
        self.assertIn('typeOf(mark(', source)
        self.check(source, prefix='name\nrange\n')

    def check(self, source, reject=False, target='CallableSignature', prefix=''):
        with tempfile.TemporaryDirectory() as tmp:
            main, support, text = [Path(tmp, name + '.flat') for name in ('Main', 'Scope', 'String')]
            main.write_text(MAIN)
            support.write_text(source)
            text.write_text(STRING)
            for files in ((main, support, text), (text, support, main)):
                with self.subTest(first=files[0].name):
                    out = files[0].with_suffix('.js')
                    run = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                         cwd=tmp, capture_output=True, text=True, timeout=90)
                    log = run.stdout + run.stderr
                    if reject:
                        self.assertNotEqual(run.returncode, 0)
                        self.assertIn(f"type.call-no-match: No overload of '{target}'", log)
                        self.assertIn('Scope.flat:', log)
                        self.assertFalse(out.exists())
                        continue
                    self.assertEqual(run.returncode, 0, log[-1000:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                     prefix + 'getAt 1 7 true setAt 2 9 0 true 8\n')
