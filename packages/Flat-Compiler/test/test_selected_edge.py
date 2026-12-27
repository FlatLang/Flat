"""Exercise the binder's selected-signature callbacks in both input orders."""
import re
import unittest

import test_native_scope as harness
from test_runtime_location import BINDER

MODEL = '''package probe
class Exception { public construct(String message) {} }
class Identity { public construct(visible String value) {} }
class Signature { public construct(visible Identity identity) {} }
class Resolution { public construct(visible Signature? selected) {} }
class Edge { public construct(visible Signature target, visible Int id) {} }
class Candidates {
    public construct(visible Edge[] entries) {}
    public firstOrNull(test(Edge candidate) -> Bool) -> Edge? => null {
        for (entry in entries) {
            if (test(entry)) return entry
        }
    }
}
class Binder {
    public lookup(Candidates edges, Resolution resolution) -> Edge? => null {
BODY
    }
}
'''
MAIN = '''package probe
class Main { public static main() {
    let other = Edge(Signature(Identity("sum:1")), 1)
    let hit = Edge(Signature(Identity("sum:2")), 2)
    let later = Edge(Signature(Identity("sum:2")), 3)
    let resolution = Resolution(Signature(Identity("sum:2")))
    let binder = Binder()
    let found = binder.lookup(Candidates([other, hit, later]), resolution)
    external { console.log(#{found} === #{hit}); }
} }
'''


class SelectedEdge(unittest.TestCase):
    check = harness.NativeScope.check

    def test_selected(self):
        source = BINDER.read_text()
        branch = source.split('    namedConstructorEdge(String name,', 1)[1].split('\n    }', 1)[0]
        body = branch[branch.index('let selected = resolution.selected'):]
        self.check(MODEL.replace('BODY', body), 'true\n', main_source=MAIN)
        # Extract only the checked lookup. The static path adapts the edge after selection.
        guard = 'if (!selected) throw Exception("Callback call has no selected signature")'
        lines = [line.strip() for line in source.splitlines()]
        starts = [i - 1 for i, line in enumerate(lines) if line == guard]
        self.assertEqual(len(starts), 2)
        lookup = [
            'let selected = resolution.selected',
            guard,
            'let selectedIdentity = selected.identity.value',
            'let result = boundCalls.firstOrNull({ _.target.identity.value == selectedIdentity })',
            'if (!result) throw Exception("Resolved callback has no bound invocation")',
        ]
        returns = [
            ['return staticCallResult(value, result, declarationContext, constructors, typeHierarchy,',
             'callbackScope ? callbackScope.asyncFunction : (scopedTypeResolver && scopedTypeResolver.asyncMethod))'],
            ['return result'],
        ]
        for start, tail in zip(starts, returns):
            with self.subTest(callback=tail[0]):
                end = start + len(lookup)
                block = lines[start:end]
                self.assertEqual(block, lookup)
                self.assertEqual(lines[end:end + len(tail)], tail)
                callback = '\n'.join([*block, 'return result'])
                self.check(MODEL.replace('BODY', callback.replace('boundCalls.', 'edges.')), 'true\n', main_source=MAIN)

    def test_unchecked(self):
        bad = 'return edges.firstOrNull((edge) => edge.target.identity.value == resolution.selected.identity.value)'
        self.check(MODEL.replace('BODY', bad), None, "No overload of 'firstOrNull'", main_source=MAIN)


class ExtensionSelection(unittest.TestCase):
    check = harness.NativeScope.check
    source = BINDER.with_name('PrimitiveExtensionCall.flat').read_text()
    tail = source.split('        if (!selected.resolved) {', 1)[1].split('\n    }', 1)[0]

    def test_adapted(self):
        body = self.tail.split('        }\n', 1)[1].split('        let checked =', 1)[0]
        model = MODEL.replace('Candidates edges, Resolution resolution) -> Edge? => null',
                              'Candidates adaptedCalls, Resolution selected) -> Edge').replace(
            'public construct(visible Edge[] entries)', 'visible Bool isNotEmpty => true\n    public construct(visible Edge[] entries)')
        source = model.replace('BODY', body + '        throw Exception("unexpected direct path")')
        self.check(source, 'true\n', main_source=MAIN)
        for name, error in [('target', "Unknown member 'identity'"), ('result', 'type.return')]:
            unsafe = re.sub(rf'^ +if \(!{name}\) throw .*\n', '', source, flags=re.M)
            self.assertNotEqual(source, unsafe)
            self.check(unsafe, None, error, main_source=MAIN)
        unsafe = source.replace('== identity)', '== selected.selected.identity.value)')
        self.assertNotEqual(source, unsafe)
        self.check(unsafe, None, "No overload of 'firstOrNull'", main_source=MAIN)

    def test_direct(self):
        body = self.tail.split('        }\n', 1)[1].split('        if (adaptedCalls', 1)[0]
        call = self.tail.split('let checked = ', 1)[1].split('\n', 1)[0]
        model = MODEL.replace('Resolution resolution', 'Resolution selected').replace('class Binder {', '''class CallTypeChecker {
    public static check(Signature target, Edge? receiver, Int types, Int range, Int hierarchy) -> Edge => Edge(target, 2)
}
class Source { visible Int range => 0 }
class Binder {''')
        source = model.replace('BODY', body + '''        let actuals = 0
        let hierarchy = 0
        let source = Source()
        let checked = ''' + call + '\n        return checked')
        main = MAIN.replace('#{found} === #{hit}', '#{found} != null')
        self.check(source, 'true\n', main_source=main)
        unsafe = source.replace('check(target, null,', 'check(selected.selected, null,')
        self.assertNotEqual(source, unsafe)
        self.check(unsafe, None, "No overload of 'check'", main_source=main)

    def test_diagnostic(self):
        body = self.tail.split('            throw PrimitiveContextBindingException', 1)[0]
        fields = self.tail.split('BindingDiagnostic(', 1)[1].split(',\n', 1)[0]
        model = '''package probe
class Exception { public construct(String message) {} }
class Diagnostic { public construct(visible Int code, visible Int message) {} }
class Resolution { public construct(visible Diagnostic? diagnostic) {} }
class Binder {
    public lookup(Resolution selected) -> Diagnostic {
BODY
    }
}
'''
        source = model.replace('BODY', body + '            return Diagnostic(' + fields + ')')
        main ='''package probe
class Main { public static main() {
    let result = Binder().lookup(Resolution(Diagnostic(4, 3)))
    let total = result.code + result.message
    external { console.log(#{total}); }
} }'''
        self.check(source, '7\n', main_source=main)
        unsafe = re.sub(r'^ +if \(!diagnostic\) throw .*\n', '', source, flags=re.M)
        self.assertNotEqual(source, unsafe)
        self.check(unsafe, None, "Unknown member 'code'", main_source=main)

    def test_engine_scan(self):
        from test_scan_guards import FIXTURE
        from test_guard_write import GuardWrite
        fixture = BINDER.with_name('PrimitiveClassPartitionBinder_Test.flat').read_text().split(
            '`positional extension array literals use the slot after the receiver`', 1)[1]
        block = fixture.split('.typeUnits()\n', 1)[1].split('            let returned', 1)[0]
        main = '''package probe
class Main {
    public static scan(Units units) -> Object {
BLOCK        return statement
    }
    public static main() {
        let result = scan(Units(BoundType(Identity("Engine"), Methods(Method("scan")))))
        external { console.log(#{result} ? 7 : 0); }
    }
}'''.replace('BLOCK', block)
        model = FIXTURE.replace('visible Int first', 'visible Object first').replace(
            'Statements(7)', 'Statements(Identity("item"))')
        self.check(model, '7\n', main_source=main)
        for local, method in [('engine', 'functionUnits'), ('scan', 'statements')]:
            unsafe = re.sub(rf'^ +if \(!{local}\) throw .*\n', '', main, flags=re.M)
            self.assertNotEqual(main, unsafe)
            GuardWrite.check(self, unsafe, ('type.call-no-match', f"No overload of '{method}'",
                                            (5, 24, 5, 30) if local == 'engine' else (7, 32, 7, 36)), support=model)

    def test_absence(self):
        signature, prefix = self.source.split('public static bind(', 1)[1].split(') -> ', 1)[1].split('\n', 1)
        named = prefix.split('        let candidates =', 1)[0]
        empty = prefix.split('        let operands =', 1)[0].splitlines()[-1]
        model = '''package probe
class BoundCallExpression {}
class Arguments { public construct(visible Bool isNotEmpty) {} }
class Source {
    public construct(visible Arguments args) {}
    public namedArgumentValues() -> Arguments => args
}
class Candidates { public construct(visible Bool isEmpty) {} }
class Binder {
    public lookup(Source source, Candidates candidates) -> SIGNATURE
NAMEDEMPTY
        return BoundCallExpression()
    }
}'''.replace('SIGNATURE', signature).replace('NAMED', named).replace('EMPTY', empty)
        main = '''package probe
class Main { public static main() {
    let binder = Binder()
    let named = binder.lookup(Source(Arguments(true)), Candidates(false))
    let empty = binder.lookup(Source(Arguments(false)), Candidates(true))
    let found = binder.lookup(Source(Arguments(false)), Candidates(false))
    external { console.log(#{named} == null, #{empty} == null, #{found} != null); }
} }'''
        self.check(model, 'true true true\n', main_source=main)
