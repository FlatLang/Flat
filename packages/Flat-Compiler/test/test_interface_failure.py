"""Compile the binder's diagnostic calls with declared text and optional source sites."""
import re
import unittest

from test_array_signatures import BINDER
from test_constructor_text import STRING
from test_interpolated_constructor import PLUS
import test_guard_write
import test_native_scope

MODEL = '''package probe
class SourceRange { public construct(visible Int snapshot, visible Int startTokenIndex) {} }
class Member { public construct(visible String name) {} }
class Syntax { public construct(visible String name, visible SourceRange range) {} }
class SyntaxIslandIdentity {
    public construct(visible Int snapshot, visible String kind, visible Int ordinal) {}
}
class BindingDiagnostic {
    public construct(String code, String message, SyntaxIslandIdentity work, SourceRange site) {
        external js { console.log(#{code.text}, #{message.text}, #{work.snapshot}, #{work.kind.text}, #{work.ordinal}, #{site.startTokenIndex}); }
    }
}
class Exception { public construct(String message) { external js { console.log(#{message.text}); } } }
class PrimitiveContextBindingException extends Exception {
    public construct(BindingDiagnostic diagnostic) { super("context") }
}
'''
MAIN = '''package probe
class Main {
HELPER
    RECEIVERrun(Member member, Syntax syntax, SourceRange? implementationRange, native String raw) {
        let range = syntax.range
        let name = member.name
        throw CALL
    }
    public static main() {
        let site = SourceRange(23, 17)
        try { OWNER.run(Member("slot"), Syntax("slot", site), SITE, "raw") } catch (Exception e) {}
    }
}
'''


class InterfaceFailure(unittest.TestCase):
    check = test_guard_write.GuardWrite.check

    def setUp(self):
        source = BINDER.read_text()
        start = source.index('    static interfaceFailure(')
        helper = source[start:source.index('\n    }', start) + 6]
        self.main = MAIN.replace('HELPER', helper)
        self.calls = re.findall(r'throw (interfaceFailure\("[^"]+",\s*"[^"]+", \w+(?:\.range)?\))', source)

    def replay(self, call, expected, static=False, site='site', error=None):
        main = self.main.replace('RECEIVER', 'static ' if static else '').replace('OWNER', 'Main' if static else 'Main()')
        main = main.replace('SITE', site).replace('CALL', call)
        self.check(main, error, support=MODEL, extra=[('String.flat', STRING), PLUS], expected=expected)

    def test_diagnostics(self):
        expected_calls = [
            "binding.ambiguous-member Conflicting applications of 'slot'",
            "type.interface-visibility Missing visible property 'slot'",  # direct
            "type.interface-visibility Missing visible property 'slot'",  # inherited
            "type.interface-result Invalid interface result for 'slot'",
            "type.interface-ambiguous Ambiguous interface slot for 'slot'",
            "type.interface-signature Incompatible inherited signature for 'slot'",
            "type.interface-result Invalid interface result for 'slot'",
            "type.interface-ambiguous Ambiguous interface slot for 'slot'",
        ]
        sites = ['syntax.range', 'syntax.range', 'range', 'range', 'syntax.range'] + ['implementationRange'] * 3
        self.assertEqual([call.rsplit(', ', 1)[-1][:-1] for call in self.calls], sites)
        self.assertEqual(len(self.calls), len(expected_calls))
        for call, expected, site in zip(self.calls, expected_calls, sites):
            with self.subTest(call=call):
                self.replay(call, expected + ' 23 interface-method 17 17\ncontext\n',
                            static=site == 'implementationRange')
        self.replay(self.calls[-1], "Ambiguous interface slot for 'slot'\n", static=True, site='null')

    def test_inherited_field_requires_declaring_class(self):
        body = BINDER.read_text().split('    inheritedRead(', 1)[1]
        block = body.split('if (view.kind() == "generic-instance") {', 1)[1].split('let applied =', 1)[0]
        model = '''package probe
class PrimitiveClassSyntax { public construct(visible Int id) {} }
class DeclarationIdentity { public construct(visible Int id) {} }
class CallableSignature {}
class PrimitiveResolvedDeclarationContext {
    public construct(visible PrimitiveClassSyntax? syntax, visible Int id) {}
    public classFor(DeclarationIdentity identity) -> PrimitiveClassSyntax? {
        external js { console.log("class", #{identity.id}); }
        return syntax
    }
    public scopeFor(DeclarationIdentity identity) -> PrimitiveResolvedDeclarationContext {
        external js { console.log("scope", #{identity.id}); }
        return PrimitiveResolvedDeclarationContext(null, 3)
    }
}
class PrimitiveClassParameters {
    public static bind(PrimitiveClassSyntax syntax, DeclarationIdentity owner,
        PrimitiveResolvedDeclarationContext? declarationContext = null,
        CallableSignature[] callables = CallableSignature[]) -> Int {
        if (!declarationContext) return 0
        let scope = declarationContext.id
        external js { console.log(#{syntax.id}, #{owner.id}, #{scope}); }
        return syntax.id
    }
}
class Exception { public construct(String message) { external js { console.log(#{message.text}); } } }
'''
        main = '''package probe
class Main {
    public static read(PrimitiveResolvedDeclarationContext context, DeclarationIdentity identity, CallableSignature[] constructors) {
        BLOCK
        external js { console.log(#{parameters}); }
    }
    public static main() {
        let identity = DeclarationIdentity(2)
        read(PrimitiveResolvedDeclarationContext(PrimitiveClassSyntax(1), 4), identity, CallableSignature[])
        try { read(PrimitiveResolvedDeclarationContext(null, 4), identity, CallableSignature[]) } catch (Exception e) {}
    }
}
'''.replace('BLOCK', block.strip())
        self.check(main, support=model, extra=[('String.flat', STRING), PLUS],
                   expected='class 2\nscope 2\n1 2 3\n1\nclass 2\nInherited field requires a declaring class\n')

    def test_nested_eager_reads(self):
        item = 'package probe\nclass Item { public construct(visible Int n) {} }'
        sink = """package probe
class Sink {
    public take(Int n, Int tag = 4) -> Int { external js { console.log('take', #{n}, #{tag}); } return n }
}
"""
        main = """package probe
class Main {
    static read(Item item) -> Int { external js { console.log('read'); } return item.n }
    effect() -> Int { external js { console.log('effect'); } return 8 }
    getSink(Sink sink) -> Sink => sink
    public run(Sink sink, Item? item) -> Int {
        if (!item) return 0
        return CALL
    }
    public static main(String[] args) {
        let a = Main().run(Sink(), Item(7))
        let b = Main().run(Sink(), null)
        external js { console.log(#{a}, #{b}); }
    }
}
"""
        for call, trace in [('sink.take(read(item), effect())', 'read\neffect\ntake 7 8\n7 0\n'),
                            ('sink.take(n: read(item), tag: effect())', 'read\neffect\ntake 7 8\n7 0\n'),
                            ('sink.take(n: read(item))', 'read\ntake 7 4\n7 0\n')]:
            with self.subTest(call=call):
                self.check(main.replace('CALL', call), support=item, extra=[('Sink.flat', sink)], expected=trace)

        lazy = sink.replace('take(Int', 'take(lazy Int')
        competing = sink.replace('    public take', '    public take(Bool n) -> Int => 2\n    public take')
        for model, call, start, token in [
                (sink, 'getSink(sink).take(read(item))', 35, 75),
                (sink, 'sink.take(effect(), read(item))', 36, 76),
                (sink, 'sink.take(tag: effect(), n: read(item))', 44, 80),
                (lazy, 'sink.take(read(item))', 26, 72),
                (competing, 'sink.take(read(item))', 26, 72)]:
            with self.subTest(call=call, model=model):
                self.check(main.replace('CALL', call), ('type.call-no-match', "No overload of 'read'",
                           (8, start, 8, start + 10), (token, token + 4)), support=item, extra=[('Sink.flat', model)])
        deferred = sink.replace('    public take', '    public later(func() -> Int) -> Int => func()\n    public take')
        for body, arg, line, token in [(main, 'item', 8, 68),
                (main.replace('if (!item)', 'var Item? local = item\n        if (!local)'), 'local', 9, 74)]:
            call = f'sink.later(() => read({arg}))'
            self.check(body.replace('CALL', call), ('type.call-no-match', "No overload of 'later'",
                       (line, 16, line, 16 + len(call)), (token, token + 12)), support=item, extra=[('Sink.flat', deferred)])

    def test_inherited_read_diagnostics(self):
        source = BINDER.read_text()
        start = source.index('    public static memberFailure(')
        helper = source[start:source.index('\n    }', start) + 6]
        body = source.split('    inheritedRead(', 1)[1].split('\n    }', 1)[0]
        calls = re.findall(r'throw memberFailure\(access, .*', body)
        self.assertEqual(len(calls), 2)
        model = MODEL + '''class PrimitiveMemberAccessSyntax { public construct(visible SourceRange range) {} }
'''
        integer = ('Int.flat', '''package flat/primitive/number
class Int {
    public static toString(Int value) -> String {
        native var String raw
        external js { #{raw} = "" + #{value}; }
        return String(raw)
    }
}
''')
        main = '''package probe
class Main {
HELPER
    inheritedRead(String name, SourceRange range, PrimitiveMemberAccessSyntax? access = null) -> Member? => null {
        if (!access) return null
        THROW
    }
    public static main() {
        let site = PrimitiveMemberAccessSyntax(SourceRange(23, 17))
        let reader = Main()
        reader.inheritedRead("slot", SourceRange(11, 9), null)
        try { reader.inheritedRead("slot", SourceRange(11, 9), site) } catch (Exception e) {}
    }
}
'''.replace('HELPER', helper)
        for call, message in zip(calls, ["binding.inaccessible-field Field 'slot' is not visible at 9",
                                         "binding.inaccessible-member Getter 'slot' is not visible"]):
            with self.subTest(call=call):
                self.check(main.replace('THROW', call), support=model, extra=[('String.flat', STRING), PLUS, integer],
                           expected=message + ' 23 member-access 17 17\ncontext\n')

    def test_inherited_read_requires_current_proof(self):
        main = '''package probe
class Main {
    static fail(Int n, Member access, String message) -> Exception => Exception(message)
    effect() -> Int => 1
    run(Member? access, String name) {
        GUARD
        throw fail(ARG, access, "Getter '#name' is not visible")
    }
    public static main() {}
}
'''
        for guard, arg in [('', '1'), ('if (!access) return', 'effect()')]:
            with self.subTest(arg=arg):
                self.check(main.replace('GUARD', guard).replace('ARG', arg),
                           ('type.call-no-match', "No overload of 'fail'", (7, 15, 7, 62 + len(arg))),
                           support=MODEL, extra=[('String.flat', STRING), PLUS])

    def test_required_inputs(self):
        for args, end in [('raw, member.name, range', 61), ('name, raw, range', 54), ('name, name, member', 56)]:
            with self.subTest(args=args):
                for prefix in ('Main.', ''):
                    self.replay(f'{prefix}interfaceFailure({args})', None,
                                error=('type.call-no-match', "No overload of 'interfaceFailure'",
                                       (12, 15, 12, end - 5 + len(prefix))))

    def test_argument_order(self):
        self.main = self.main.replace('    RECEIVERrun(', """    mark(String text) -> String {
        external js { console.log(#{text.text}); }
        return text
    }
    RECEIVERrun(""")
        self.replay('interfaceFailure(mark("one"), mark("two"), syntax.range)',
                    'one\ntwo\none two 23 interface-method 17 17\ncontext\n')

    def test_instance_and_callback_precedence(self):
        main = '''package probe
class Main {
    static pick(Int n) -> Exception => Exception("static")
    pick(Bool b) -> Exception => Exception("instance")
    run() { throw pick(true) }
    shadow(pick(Int) -> Exception) { throw pick(4) }
    public static main() {
        try { Main().run() } catch (Exception e) {}
        try { Main().shadow((n) => Exception("callback")) } catch (Exception e) {}
    }
}
'''
        self.check(main, support=MODEL, extra=[('String.flat', STRING), PLUS], expected='instance\ncallback\n')


TRAIT_MODEL = '''package probe
class GenericInstanceSemanticType { public construct(visible Int id) {} }
class CallableSignature { public construct(visible Int id) {} }
class PrimitiveInstanceLookup {}
class TypeHierarchyComponent {}
class SourceRange {}
class Syntax { public construct(visible String name, visible SourceRange range) {} }
class PrimitiveClassBinder {
    public construct(private PrimitiveInstanceLookup? instanceLookup = null) {}
    var TypeHierarchyComponent? typeHierarchy
    var GenericInstanceSemanticType[] appliedTraits = GenericInstanceSemanticType[]
    var CallableSignature[] constructors
    HELPER {
        return callables
    }
    public read(Syntax syntax, GenericInstanceSemanticType edge, CallableSignature[] entries) -> Int {
        appliedTraits.add(edge)
        constructors = entries
        var Int result = 0
LOOP
                    result = result * 10 + signature.id
                }
            }
        return result
    }
}
'''
TRAIT_MAIN = '''package probe
class Main { public static main() {
    let result = PrimitiveClassBinder().read(Syntax("get", SourceRange()), GenericInstanceSemanticType(9), [CallableSignature(4), CallableSignature(2)])
    external { console.log(#{result}); }
} }
'''


class TraitCall(unittest.TestCase):
    check = test_native_scope.NativeScope.check

    def test_applied_call(self):
        source = BINDER.read_text()
        start = source.index('public static appliedInstanceCandidates(')
        helper = source[start:source.index(' {', start)]
        loop = source.split('if (!syntax.staticMethod && publishedSignature) {', 1)[1].split('if (signature.identity.declaration.value', 1)[0]
        self.assertIn('in appliedInstanceCandidates(applied, syntax.name,', loop)
        self.assertIn('instanceLookup, syntax.range', loop)
        model = TRAIT_MODEL.replace('HELPER', helper).replace('LOOP', loop)
        self.check(model, '42\n', main_source=TRAIT_MAIN)
        self.check(model.replace('instanceLookup, syntax.range', 'instanceLookup, edge'), None,
                   "No overload of 'appliedInstanceCandidates'", main_source=TRAIT_MAIN)
