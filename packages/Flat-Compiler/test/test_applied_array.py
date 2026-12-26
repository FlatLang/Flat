"""Applied positional literals: storage provenance, evaluation and self-compilation."""
import unittest

import test_group_context
import test_structured_returns

BINDING = (test_structured_returns.PACKAGE.parent /
           'Flat-Name-Binding/src/flat/semantic/binding/primitive')
ARRAY = test_group_context.GroupContext.deps['Array']
BOX = '''package probe
class Box<T> { public construct(visible T[] items) {} }
'''
MAIN = '''package probe
class Main {
    public static main() {
        let box = Box<Int>(Int[])
        let count = box.items.count
        external js { console.log(#{count}); }
    }
}
'''


class AppliedArray(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check

    def test_static_literal_upcast(self):
        model = '''package probe
class Base {}
class Leaf extends Base {}
class Other {}
class Types {
 public static intType() => Leaf()
 public static doubleType() => Leaf()
}
class Checker {
 public static check(Int target, Base? receiver, Base[] arguments, Int range, Other? hierarchy = null, Int extra = -1) -> Int => arguments.count
 OVERLOAD
}
'''
        main = '''package probe
class Main {
 public static main() {
  SETUP
  let checked = Checker.check(1, Types.doubleType(), [Types.intType()], 2, Other())
  external js { console.log(#{checked}); }
 }
}
'''
        deps = dict(Model=model.replace('OVERLOAD', ''), Array=ARRAY)
        fresh = main.replace('  SETUP', '')
        self.check(fresh, deps, '1\n')
        self.check(fresh.replace('Types.doubleType()', 'null'), deps, '1\n')
        overload = ('public static check(Int target, Base? receiver, Leaf[] arguments, Int range, '
                    'Other? hierarchy = null, Int extra = -1) -> Int => 7')
        self.check(fresh, dict(Model=model.replace('OVERLOAD', overload), Array=ARRAY), '7\n')
        stored = main.replace('[Types.intType()]', 'items').replace('SETUP', 'let items = [Types.intType()]')
        self.check(stored, deps, error=('type.call-no-match', 5, 17, 72, 24, 44))
        self.check(fresh.replace('[Types.intType()]', '[Other()]'), deps,
                   error=('type.call-no-match', 5, 17, 76, 14, 38))

    def test_empty(self):
        self.check(MAIN, dict(Box=BOX, Array=ARRAY), '0\n')

    def test_unrelated_array(self):
        for params, args in [('E', 'T'), ('E, U', 'T, Bool')]:
            fake = f'package unrelated\nclass Array<{params}> {{}}\n'
            box = BOX.replace('class Box', 'import unrelated/Array\nclass Box').replace('T[]', f'Array<{args}>')
            source = MAIN.replace('Box<Int>(Int[])', 'Box<Bool>([1, false])').split('        let count')[0] + '    }\n}\n'
            self.check(source, dict(Box=box, Array=fake), error=('type.array-element-conversion', 4, 33, 38, 22, 23))

    def test_native_reference(self):
        source = '''package probe
class Main {
    public static main() { Main().run("raw", "token") }
    run(native String raw, String token) {
        let box = Box<String>([token, raw])
    }
}
'''
        string = 'package flat\nclass String { public construct(native String text) {} }\n'
        deps = dict(Box=BOX, Array=ARRAY, String=string)
        self.check(source, deps, error=('type.array-element-conversion', 5, 39, 42, 43, 44))
        self.check(source.replace('token, raw', 'raw, token'), deps,
                   error=('type.array-element-conversion', 5, 32, 35, 41, 42))
        self.check(source.replace('token, raw', 'raw'), deps,
                   error=('type.call-no-match', 5, 19, 37, 35, 44))

    def test_effects(self):
        model = test_group_context.MODEL.replace('extends TokenPattern<T> {}', '''extends TokenPattern<T> {
    public construct(Int id, Bool flag = false) { external js { console.log(#{id}); } }
}''')
        source = test_group_context.MAIN.replace('Single<Node>()', 'Single<Node>(flag: true, id: 1)', 1)
        source = source.replace('Single<Node>()', 'Single<Node>(2)')
        self.check(source, dict(Model=model, Array=ARRAY), '1\n2\n2 true\n')

    def test_self_compile_diagnostic(self):
        text = (BINDING / 'PrimitiveClassPartitionBinder_Test.flat').read_text()
        start = text.index('            var BindingDiagnostic', text.index('independently inferred positional arrays'))
        body = text[start:text.index('\n        }', start)]
        model = '''package probe
class Location { public construct(visible Int column) {} }
class Range { visible Location start = Location(39); visible Location end = Location(56) }
class BindingDiagnostic { visible String code = "type.call-no-match"; visible Range range = Range() }
class Exception { public construct(String message) {} }
'''
        main = '''package probe
class Main {
    public static main() { Main().check(BindingDiagnostic()) }
    check(BindingDiagnostic? input) {
BODY
    }
}
'''
        # Replace the throw site and test framework, retaining the actual local,
        # presence guard and all three member chains.
        lines = body.splitlines()
        lines[1:3] = ['            diagnostic = input']
        for i, line in enumerate(lines):
            if 'expect(' in line:
                read = line.split('expect(')[1].split(').toBe')[0]
                lines[i] = f'            let result{i} = {read}\n            external js {{ console.log(#{{result{i}}}); }}'
        body = '\n'.join(lines)
        self.check(main.replace('BODY', body), dict(Model=model), 'type.call-no-match\n39\n56\n')

    def test_self_compile_applied_element(self):
        text = (BINDING / 'PrimitiveClassBinder.flat').read_text()
        start = text.index('    appliedArrayElement(')
        method = text[start:text.index('\n    }', start) + len('\n    }')]
        model = '''package probe
class SemanticType { public kind() -> String => "other" }
class NullableSemanticType extends SemanticType {
    public construct(visible SemanticType underlyingType) {}
    override public kind() -> String => "nullable"
}
class ArraySemanticType extends SemanticType {
    public construct(visible SemanticType elementType) {}
    override public kind() -> String => "array"
}
class GenericInstanceSemanticType extends SemanticType {
    public construct(visible Owner declarationType, visible SemanticType[] args) {}
    override public kind() -> String => "generic-instance"
    public typeArguments() -> SemanticType[] => args
}
class Owner { public construct(visible Bool declarationIdentity) {} }
class Lookup { public isArrayDeclaration(Bool identity) -> Bool => identity }
'''
        main = '''package probe
class Main {
    var Lookup? declarationContext
    public construct(Lookup? context) { declarationContext = context }
METHOD
    show(SemanticType slot) {
        let value = appliedArrayElement(slot)
        external js { console.log(#{value} != null); }
    }
    public static main() {
        let m = Main(Lookup())
        let t = SemanticType()
        let slot = GenericInstanceSemanticType(Owner(true), [t])
        Main(null).show(slot)
        m.show(t)
        m.show(GenericInstanceSemanticType(Owner(false), [t]))
        m.show(GenericInstanceSemanticType(Owner(true), [t, t]))
        m.show(NullableSemanticType(slot))
        m.show(ArraySemanticType(t))
    }
}
'''
        self.check(main.replace('METHOD', method), dict(Model=model), 'false\nfalse\nfalse\nfalse\ntrue\ntrue\n')
