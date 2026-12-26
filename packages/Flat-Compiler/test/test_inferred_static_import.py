"""A bare static import must use the selected overload's settled result."""
import json
import re
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_array_signatures import BINDER
import test_native_scope

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package probe
import static probe/ReadLine
class Main {
    public static async create(String value) {
        if (!boolQuestion(value)) return
        external { console.log('write'); }
    }
    public static async main() {
        create("no")
        create("yes")
    }
}
'''
OWNER = '''package probe
class ReadLine {
    public static async boolQuestion(String value, String? message = null) => Bool.fromString(question(value))
    public static async question(String value) -> String {
        external { console.log(#{value}); }
        return value
    }
}
class Bool {
    public static fromString(String value) => value == "yes" ? true : false
}
'''


class InferredStaticImport(unittest.TestCase):
    def check(self, owner=OWNER, main=MAIN, expected='no\nyes\nwrite\n', error=None, overlay=None):
        with tempfile.TemporaryDirectory() as tmp:
            caller, provider = Path(tmp, 'Main.flat'), Path(tmp, 'ZReadLine.flat')
            caller.write_text(main)
            provider.write_text(owner)
            sources = [caller, provider]
            if overlay:
                extra = Path(tmp, 'Main.js.flat')
                extra.write_text(overlay)
                sources.append(extra)
            baseline = None
            for capacity in (1, 3):
                for order in (sources, sources[::-1]):
                    first = order[0]
                    with self.subTest(capacity=capacity, first=first.name):
                        out = Path(tmp, f'{capacity}-{first.stem}.js')
                        run = subprocess.run(['node', CLI, *order, '-threads', str(capacity),
                                              '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                             cwd=tmp, text=True, capture_output=True, timeout=90)
                        log = run.stdout + run.stderr
                        self.assertFalse(Path(str(out) + '.flat-incremental.json.lock').exists())
                        if not error:
                            self.assertEqual(run.returncode, 0, log[-1200:])
                            if baseline is None:
                                baseline = out.read_bytes()
                            self.assertEqual(out.read_bytes(), baseline)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)
                            continue
                        self.assertNotEqual(run.returncode, 0, log)
                        self.assertFalse(out.exists())
                        self.assertFalse(Path(str(out) + '.flat-incremental.json').exists())
                        report, = [json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"')]
                        self.assertTrue(report['cleanupSettled'])
                        if error == 'cycle':
                            self.assertIn('cyclic', report['terminalFailure'])
                            continue
                        self.assertTrue(report['complete'])
                        record, = report['records']
                        code, message, column, token = error
                        self.assertEqual((record['code'], record['message']), (code, message))
                        self.assertEqual(Path(record['source']), caller.resolve())
                        self.assertEqual(record['range'], dict(startLine=5, startColumn=column, endLine=5,
                                                               endColumn=33, startTokenIndex=token, endTokenIndex=26))

    def test_async_chain(self):
        self.check()

    def test_wrong_result(self):
        self.check(OWNER.replace('true : false', '1 : 0'),
                   error=('type.unary', "Operator '!' is invalid for 'primitive:Int'", 13, 21))

    def test_wrong_argument(self):
        self.check(OWNER.replace('String value,', 'Int value,').replace('question(value)', 'question("yes")'),
                   error=('type.call-no-match', "No overload of 'boolQuestion' accepts the supplied receiver and arguments", 14, 22))

    def test_ready_exact_overload_beats_pending_optional(self):
        # The optional sibling depends on Main. Waiting for all matches would cycle.
        main = MAIN.replace('class Main {', '''class Main {
    public static response(String text) => text == "yes" ? true : false''')
        owner = OWNER.replace('Bool.fromString(question(value))', '''Main.response(value)
    public static async boolQuestion(String value) -> Bool => false''')
        self.check(owner, main, expected='')

    def test_lexical_method_shadows_pending_import(self):
        main = MAIN.replace('class Main {', '''class Main {
    public static response(String text) => text == "yes" ? true : false
    public static boolQuestion(String value) -> Bool => true''')
        self.check(OWNER.replace('Bool.fromString(question(value))', 'Main.response(value)'),
                   main, expected='write\nwrite\n')

    def test_import_cycle_cannot_publish_a_result(self):
        main = MAIN.replace('class Main {', '''class Main {
    public static async response(String text) => boolQuestion(text)''')
        self.check(OWNER.replace('Bool.fromString(question(value))', 'Main.response(value)'),
                   main, error='cycle')

    def test_nested_named_argument(self):
        owner = OWNER.replace('class ReadLine {', '''class ReadLine {
    public static accept(Bool flag) -> Bool => flag''')
        self.check(owner, MAIN.replace('!boolQuestion(value)', '!accept(flag: boolQuestion(value))'))

    def test_named_import(self):
        self.check(main=MAIN.replace('!boolQuestion(value)', '!boolQuestion(value: value)'))

    def test_constructor_argument(self):
        main = MAIN.replace('class Main {', '''class Box { public construct(visible Bool accepted) {} }
class Main {''').replace('if (!boolQuestion(value))', 'let box = Box(boolQuestion(value))\n        if (!box.accepted)')
        self.check(main=main)

    def test_overlay_on_inherited_consumer(self):
        # The overlay supplies create and its lexical import. The base, parent,
        # and unrelated sibling occupy distinct slots before the provider settles.
        base = '''package probe
class Main extends Parent {
    public static async main() {
        create("no")
        create("yes")
    }
}
'''
        overlay = MAIN.split('    public static async main()', 1)[0] + '}\n'
        owner = OWNER.replace('class ReadLine {', 'class Parent {}\nclass Sibling {}\nclass ReadLine {')
        self.check(owner, base, overlay=overlay)


MODEL = '''package probe
class Exception { public construct(String message) {} }
class DeclarationIdentity { public construct(visible Int value) {} }
class PrimitivePendingImport extends Exception {
    public construct(visible DeclarationIdentity owner) { super("pending") }
}
class Type { public kind() -> String => "Bool" }
class CallableSignature { visible Type returnType => Type()
    visible DeclarationIdentity identity => DeclarationIdentity(7) }
class OverloadResolution { public construct(visible CallableSignature? selected) {} }
class Call { visible CallableSignature target => CallableSignature() }
class Calls { public firstOrNull(test(Call entry) -> Bool) -> Call? => test(Call()) ? Call() : null }
class Binder {
HELPER
    public resolve() -> OverloadResolution => OverloadResolution(CallableSignature())
    public invoke(DeclarationIdentity? imported = null) -> Call {
        let calls = Calls()
        let resolution = resolve()
BODY
    }
}
'''
ENTRY = '''package probe
class Main { public static main() {
    let binder = Binder()
    let a = binder.invoke(DeclarationIdentity(1))
    let b = binder.invoke()
    external { console.log(#{a.target.identity.value}, #{b.target.identity.value}); }
} }
'''
LOOKUPS = '''package probe
class Exception { public construct(String message) {} }
class Identity { public construct(visible String name) {} }
class Type { public value() -> Int => 1 }
class Method { public construct(visible String name) {} visible Type returnType => Type() }
class Methods {
    public construct(visible Method entry) {}
    public firstOrNull(test(Method item) -> Bool) -> Method? => test(entry) ? entry : null
}
class BoundType {
    public construct(visible Identity identity, visible Methods methods) {}
    public functionUnits() -> Methods => methods
}
class Units {
    public firstOrNull(test(BoundType item) -> Bool) -> BoundType? {
        let first = BoundType(Identity("Tools"), Methods(Method("boolQuestion")))
        let second = BoundType(Identity("Answer"), Methods(Method("fromString")))
        if (test(first)) return first
        if (test(second)) return second
        return null
    }
}
class Binder {
    public verify(Units units) -> Int {
BODY
    }
}
'''
VERIFY = '''package probe
class Main { public static main() {
    let result = Binder().verify(Units())
    external { console.log(#{result}); }
} }
'''


class ImportSnapshots(unittest.TestCase):
    check = test_native_scope.NativeScope.check

    def test_selection(self):
        source = BINDER.read_text()

        def method(signature):
            pattern = rf'^([ \t]+){re.escape(signature)}.*?^\1}}$'
            match = re.search(pattern, source, re.M | re.S)
            self.assertIsNotNone(match, f'Missing binder method: {signature}')
            return match.group()

        helper = method('selectedStatic(OverloadResolution ')
        # bindNamedStaticDefault also selects a signature, but uses indexed calls.
        imported = method('importedCall(PrimitiveCallSyntax ')
        start = imported.index('let selected = selectedStatic(')
        end = imported.index('return invocation', start) + len('return invocation')
        body = imported[start:end]
        model = MODEL.replace('HELPER', helper).replace('BODY', body)
        self.check(model, '7 7\n', main_source=ENTRY)
        unchecked = model.replace('selected.returnType.kind()', 'resolution.selected.returnType.kind()')
        self.assertNotEqual(unchecked, model)
        self.check(unchecked, None, "Unknown member 'returnType'", main_source=ENTRY)
        unchecked = model.replace('owner && ', '')
        self.assertNotEqual(unchecked, model)
        self.check(unchecked, None, "No overload of 'PrimitivePendingImport'", main_source=ENTRY)
        unchecked = re.sub(r'^ +if \(!invocation\) throw .*\n', '', model, flags=re.M)
        self.assertNotEqual(unchecked, model)
        self.check(unchecked, None, "type.return", main_source=ENTRY)

    def test_lookups(self):
        source = BINDER.with_name('PrimitiveClassPartitionBinder_Test.flat').read_text()
        fixture = source.split('`static import waits for the inferred async result of an inferred conversion`', 1)[1]
        block = fixture.split('.typeUnits()\n', 1)[1].split('            expect(', 1)[0]
        model = LOOKUPS.replace('BODY', block + '        return question.returnType.value() + conversion.returnType.value()')
        self.check(model, '2\n', main_source=VERIFY)
        for name in ('tools', 'answer', 'question', 'conversion'):
            with self.subTest(unguarded=name):
                unsafe = re.sub(rf'^ +if \(!{name}\) throw .*\n', '', model, flags=re.M)
                self.assertNotEqual(unsafe, model)
                error = "No overload of 'functionUnits'" if name in ('tools', 'answer') else "Unknown member 'returnType'"
                self.check(unsafe, None, error, main_source=VERIFY)
