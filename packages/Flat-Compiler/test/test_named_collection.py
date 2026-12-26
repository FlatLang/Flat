"""Named constructor literals use the mapped collection element type."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ITEM = """package flat
class String { public construct(visible native String text) {} }
"""
MAIN = """package probe
class Option {
    public construct(visible String name, visible String[] aliases, Int: count = 0) {}
}
class Main {
    public static main() {
        let item = Option("--target", aliases: ["-t"])
        let result = item.aliases.count
        external js { console.log(#{result}); }
    }
}
"""


class NamedCollection(unittest.TestCase):
    def check(self, main=MAIN, item=ITEM, error=None, expected='1\n', declared=True):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'String.flat'
            src.write_text(main)
            ext.write_text(item)
            array = CLI.parents[2] / 'test-fixtures/field-array-literal/Array.flat'
            files = (src, ext, array) if declared else (src, ext)
            for i, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         expected)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record["code"], error[0], record)
                    self.assertIn(error[1], record['message'])
                    self.assertEqual(Path(record['source']).resolve(), src.resolve())
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error[2])

    def test_explicit_fresh_array_not_mutable_covariance(self):
        model = '''package probe
class Statement {}
class Local extends Statement {}
'''
        main = '''package probe
class Main {
    public static main() { Main().run() }
    planned(Statement[] items) -> Int => items.count
    emit(Int n) { external js { console.log(#{n}); } }
    run() {
        let Statement[] setup = [Local()]
        emit(planned(setup))
    }
}
'''
        self.check(main, model)
        for declaration in ('let', 'let Local[]', 'var Local[]'):
            self.check(main.replace('let Statement[]', declaration), model,
                       error=('type.call-no-match', "'planned'", (8, 14, 8, 28)))

    def test_self_compile_array_declaration_lookup(self):
        # Compile the binder's actual method, including its nullable reads. Only
        # the surrounding declarations are reduced to the contracts it uses.
        context = (CLI.parents[3] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
                   / 'PrimitiveResolvedDeclarationContext.flat').read_text()
        start = context.index('    public isArrayDeclaration(')
        method = context[start:context.index('\n    }', start) + len('\n    }')]
        model = '''package probe
class DeclarationIdentity { public construct(visible Entry? selected) {} }
class Syntax { public construct(visible String? enclosingPath) {} }
class Entry { public construct(visible String qualified, visible Syntax? syntax) {} }
class Lookup { public declaration(DeclarationIdentity identity) -> Entry? => identity.selected }
'''
        main = '''package probe
class Main {
    visible Lookup lookup = Lookup()
METHOD
    show(Entry? item) {
        let result = isArrayDeclaration(DeclarationIdentity(item))
        external js { console.log(#{result}); }
    }
    public static main() {
        let m = Main()
        m.show(null)
        m.show(Entry("flat/Array", null))
        m.show(Entry("flat/Array", Syntax("Outer")))
        m.show(Entry("unrelated/Array", Syntax(null)))
        m.show(Entry("flat/Array", Syntax(null)))
        m.show(Entry("flat/datastruct/list/Array", Syntax(null)))
    }
}
'''
        self.check(main.replace('METHOD', method), model, declared=False,
                   expected='false\nfalse\nfalse\nfalse\ntrue\ntrue\n')

    def test_literal_storage_requires_the_resolved_array_owner(self):
        main = '''package probe
IMPORT
class Expr {}
class Child extends Expr {}
class Call {
    public construct(Expr receiver, Array<Expr> args, Bool flag = false) { external js { console.log('long'); } }
    public construct(Int receiver, Int flag) {}
}
class Main {
    public static main() {
        let x = Call(Expr(), [Child()])
    }
}
'''
        other = """package unrelated
class Array<E> { public construct(native_array E[] data, Int size) { external js { console.log('fake'); } } }
"""
        for path in ('flat/datastruct/list/Array', 'flat/datastruct/list', ''):
            source = main.replace('IMPORT', 'import ' + path if path else '')
            self.check(source, other, expected='long\n')
        imported = main.replace('IMPORT', 'import unrelated/Array')
        self.check(imported.replace('[Child()]', 'Array<Expr>([Expr()], 1)'), other,
                   expected='fake\nlong\n')
        self.check(imported.replace('Call(Expr(), [Child()])', '[Child()]'), other, expected='')
        self.check(imported.replace('unrelated/Array', 'flat/Array'),
                   other.replace('package unrelated', 'package flat'), expected='fake\nlong\n')
        for element in ('Child', 'Expr'):
            source = imported.replace('[Child()]', f'[{element}()]')
            self.check(source, other, error=('type.call-no-match', "'Call'", (11, 17, 11, 35 + len(element))))
        self.check(imported.replace('unrelated/Array', 'unrelated/Array as Other'), other,
                   error=('binding.import-alias-unsupported', 'unrelated/Array', (2, 1, 2, 32)))
        existing = main.replace('IMPORT', '').replace('let x = Call(Expr(), [Child()])',
            'let Child[] items = [Child()]\n        let x = Call(Expr(), items)')
        self.check(existing, other, error=('type.call-no-match', "'Call'", (12, 17, 12, 36)))

    def test_user_string_array_is_not_text_storage(self):
        main = '''package probe
class String {}
class Left extends String {}
class Right extends String {}
class Main {
    public static main() { Main().run() }
    accept(String[] items) {
        let n = items.count
        external js { console.log(#{n}); }
    }
    run() {
        accept([Left(), Right()])
    }
}
'''
        self.check(main, expected='2\n')
        self.check(main.replace('Left(), Right()', '"text"'),
                   error=('type.array-element-conversion', 'Text adaptation cannot target a noncanonical String declaration', (12, 17, 12, 23)))

    def test_implicit_mixed_array_defaults(self):
        model = '''package probe
class Base {}
class Child extends Base { public construct() { external js { console.log('child'); } } }
class Other {}
'''
        main = '''package probe
class Main {
    public static main() { Main().run() }
    arg() -> Int { external js { console.log('body'); } return 3; }
    mainUnit(Base[] types = Base[], Int gap = types.count, Int body = 0, Bool flag = false) -> Int {
        return gap + body
    }
    run() {
        let result = mainUnit([Child()], body: arg())
        external js { console.log(#{result}); }
    }
}
'''
        for owner in ('', 'this.'):
            self.check(main.replace('= mainUnit(', '= ' + owner + 'mainUnit('), model,
                       expected='child\nbody\n4\n')
        self.check(main.replace('[Child()]', '[Other()]'), model,
                   error=('type.array-element-conversion', 'Array element', (9, 32, 9, 39)))
        for bad in ('wrong: arg()', 'body: false', 'types: Base[]'):
            self.check(main.replace('body: arg()', bad), model,
                       error=('type.call-no-match', "'mainUnit'", (9, 22, 9, 43 + len(bad))))

    def test_mixed_array_statements(self):
        main = '''package probe
class Main {
    public static main() { Main().run() }
    item() -> Int { external js { console.log('item'); } return 1; }
    body() -> Int { external js { console.log('body'); } return 3; }
    take(Int[] items, Bool: silent = true, Int n = 0) -> Int {
        let size = items.count
        external js { console.log(#{size}, #{silent}, #{n}); }
        return n
    }
    run() {
        let silent = false
        CALL
    }
}
'''
        for owner in ('', 'this.'):
            for prefix, flag in [('silent: false, ', 'false'), ('silent, ', 'false'), ('', 'true')]:
                call = f'{owner}take([item()], {prefix}n: body())'
                with self.subTest(call=call):
                    self.check(main.replace('CALL', call), expected=f'item\nbody\n1 {flag} 3\n')
            call = f'{owner}take([1], bogus: 3)'
            self.check(main.replace('CALL', call), error=('type.call-no-match', "'take'", (13, 9, 13, 9 + len(call))))
            call = f'{owner}take([1], false, n: 3)'
            col = 9 + call.index('false')
            self.check(main.replace('CALL', call), error=('type.call-label-required', "'silent'", (13, col, 13, col + 5)))

    def test_mixed_array_local_shadows_method(self):
        main = '''package probe
class Main {
    public static main() { Main().run(5) }
    take(Int[] items, Int body = 0) -> Int { return body; }
    run(Int take) {
        let n = take([1], body: 3)
        external js { console.log(#{n}); }
    }
}
'''
        self.check(main.replace('= take(', '= this.take('), expected='3\n')
        callback = main.replace('run(5)', 'run((items) => 99)').replace('Int take', 'take(Int[] items) -> Int')
        for source, declared in [(main, True), (callback, False)]:
            self.check(source, declared=declared,
                       error=('type.call-no-match', "Local 'take'", (6, 17, 6, 35)))

            statement = source.replace('let n = ', '').replace('        external js { console.log(#{n}); }\n', '')
            self.check(statement, declared=declared,
                       error=('type.call-no-match', "Local 'take'", (6, 9, 6, 27)))

    def test_mixed_array_preserves_promise(self):
        main = '''package probe
class Main {
    public static main() { Main().run() }
    async take(String[] items, Int gap = items.count, Int body = 0) -> Int { return gap + body; }
    arg() -> Int { external js { console.log('body'); } return 3; }
    run() {
        let result = take(["text"], body: arg())$
        external js { #{result}.then(n => console.log(n)); }
    }
}
'''
        for args, result in [('body: arg()', 4), ('gap: 7, body: arg()', 10), ('body: arg(), gap: 7', 10)]:
            self.check(main.replace('body: arg()', args), expected=f'body\n{result}\n')

    def test_mixed_nullable_text_input(self):
        string = '''package flat
class String {
    public construct(native String text) { external js { console.log(#{text}); } }
}
'''
        main = '''package probe
class Main {
    public static main() { Main().run("raw") }
    first() -> Int { external js { console.log('first'); } return 1; }
    mainUnit(Int[] types, Bool flag = false, String? externalName = null, Int last = 7) -> Int {
        return types.count + last
    }
    run(native String raw) {
        let n = mainUnit([first()], externalName: "selectedMain")
        external js { console.log(#{n}); }
    }
}
'''
        for owner in ('', 'this.'):
            source = main.replace('= mainUnit(', '= ' + owner + 'mainUnit(')
            self.check(source, string, expected='first\nselectedMain\n8\n')
            suppressed = source.replace('    mainUnit(', '    async mainUnit(').replace(
                '"selectedMain")', '"selectedMain")$').replace('console.log(#{n});', '#{n}.then(value => console.log(value));')
            self.check(suppressed, string, expected='first\nselectedMain\n8\n')
            self.check(source.replace('"selectedMain"', 'null'), string, expected='first\n8\n')
            native = '    mainUnit(Int[] types, Bool flag = false, native String externalName = "", Int last = 7) -> Int { return 42; }\n'
            self.check(source.replace('    run(native', native + '    run(native'), string,
                       expected='first\n42\n')
            self.check(source.replace('"selectedMain"', 'raw'), string,
                       error=('type.call-no-match', "'mainUnit'", (9, 17, 9, 55 + len(owner))))

    def test_mixed_array_rejects_native_text_reference(self):
        main = '''package probe
class Main {
    public static main() { Main().run("raw") }
    take(String[] items, Int gap = 7, Int body = 0) -> Int { return body; }
    run(native String raw) {
        let n = take([raw], body: 3)
        external js { console.log(#{n}); }
    }
}
'''
        self.check(main.replace('[raw]', '["text"]'), expected='3\n')
        self.check(main, error=('type.call-no-match', "'take'", (6, 17, 6, 37)))

    def test_bound_call_optional_receiver(self):
        # Exercise the real overload signatures with observable constructor selection.
        path = CLI.parents[3] / 'Flat-Bound-IR/src/flat/bound/BoundCallExpression.flat'
        signatures = path.read_text().split('    public construct(')[1:]
        self.assertEqual(len(signatures), 2)
        model = '''package probe
class SourceRange {}
class SemanticType {}
class CallableSignature {}
class TypeConversion {}
class BoundExpression {}
class Native extends BoundExpression { public construct(Int n) { external js { console.log(#{n}); } } }
class BoundCallExpression {
'''
        for index, signature in enumerate(signatures):
            model += '    public construct(' + signature.split(')')[0] + ') { external js { console.log(' + str(index) + '); } }\n'
        model += '}\n'
        main = '''package probe
class Main {
    public static main() {
        let target = CallableSignature()
        let conversion = TypeConversion()
        let call = BoundCallExpression(SourceRange(), SemanticType(), target, null,
            [Native(1), Native(2)], [conversion, conversion])
    }
}
'''
        self.check(main, model, expected='1\n2\n0\n')
        self.check(main.replace('target, null', 'target'), model, expected='1\n2\n1\n')
        self.check(main.replace('target, null', 'target, 42'), model,
                   error=('type.call-no-match', "'BoundCallExpression'", (6, 20, 7, 62)))
        existing = main.replace('let call =', 'let Native[] items = [Native(1), Native(2)]\n        let call =').replace(
            '[Native(1), Native(2)],', 'items,')
        self.check(existing, model, error=('type.call-no-match', "'BoundCallExpression'", (7, 20, 8, 45)))

    def test_structured_implicit_signature(self):
        model = '''package probe
class SemanticType {}
class Primitive extends SemanticType {}
class Collection extends SemanticType { public construct() { external js { console.log('collection'); } } }
class SemanticTypes {
    public static intType() -> Primitive { external js { console.log('int'); } return Primitive(); }
}
'''
        main = '''package probe
class Main {
    public static main() { Main().run() }
    invalidSignature(SemanticType[] signature) {
        let n = signature.count
        external js { console.log(#{n}); }
    }
    run() {
        invalidSignature([SemanticTypes.intType()])
    }
}
'''
        self.check(main, model, expected='int\n1\n')
        self.check(main.replace('[SemanticTypes.intType()]', '[Collection(), SemanticTypes.intType()]'),
                   model, expected='collection\nint\n2\n')
        self.check(main.replace('[SemanticTypes.intType()]', '[false]'), model,
                   error=('type.array-element-conversion', 'Array element', (9, 27, 9, 32)))
        existing = main.replace('invalidSignature([SemanticTypes.intType()])',
                                'let Primitive[] items = [SemanticTypes.intType()]\n        invalidSignature(items)')
        self.check(existing, model, error=('type.call-no-match', "'invalidSignature'", (10, 9, 10, 32)))
        fake = '''package unrelated
class Array<E> { public construct(native_array E[] data, visible Int count) {} }
'''
        imported = main.replace('package probe', model.replace('package probe', 'package probe\nimport unrelated/Array'))
        self.check(imported.replace('SemanticType[] signature', 'Array<SemanticType> signature'), fake,
                   error=('type.call-no-match', "'invalidSignature'", (17, 9, 17, 52)))

    def test_competing_constructor_array_destinations(self):
        main = '''package probe
class Main {
    public static main() {
        let call = Call(Expr(), [Native()], [Conv()])
    }
}
'''
        model = '''package probe
class Expr { public construct() { external js { console.log("receiver"); } } }
class Native extends Expr { public construct() { external js { console.log("argument"); } } }
class Conv { public construct() { external js { console.log("conversion"); } } }
class Call { CTORS }
'''
        longer = '''public construct(Expr receiver, Expr[] args, Conv[] conversions, Bool flag = false) {
        external js { console.log("long", #{flag}); }
    }'''
        shorter = '''public construct(Expr[] args, Conv[] conversions, Bool flag = false) {
        external js { console.log("short"); }
    }'''
        exact = '''public construct(Expr receiver, Native[] args, Conv[] conversions) {
        external js { console.log("exact"); }
    }'''
        events = 'receiver\nreceiver\nargument\nconversion\n'
        for first, second in ((longer, shorter), (shorter, longer)):
            source = model.replace('CTORS', first + '\n' + second)
            self.check(main, source, expected=events + 'long false\n')
            self.check(main.replace('[Native()]', '[Conv()]'), source,
                       error=('type.call-no-match', "'Call'", (4, 20, 4, 52)))
        self.check(main, model.replace('CTORS', longer + '\n' + exact), expected=events + 'exact\n')
        ambiguous = longer.replace('Bool flag = false', 'Int flag = 1')
        self.check(main, model.replace('CTORS', longer + '\n' + ambiguous),
                   error=('type.call-ambiguous', "'Call'", (4, 20, 4, 54)))

    def test_mixed_constructor_text_field(self):
        main = '''package probe
class File { public construct(visible String normalizedLocation) {} }
class Command {
    public construct(String path, Bool flag = false) {}
    public construct(String[] args, Bool flag = false) {
        let n = args.count
        external js { console.log("args", #{n}); }
    }
}
class Main {
    public static main() { Main().run("native") }
    run(native String raw) {
        let root = File("root")
        let command = Command(VALUE)
    }
}
'''
        string = '''package flat
class String {
    public construct(native String text) { external js { console.log(#{text}); } }
}
'''
        for value in ('["-f", root.normalizedLocation]', '[root.normalizedLocation, "-f"]'):
            self.check(main.replace('VALUE', value), string, expected='root\n-f\nargs 2\n')
        for value, bad in [('[raw, root.normalizedLocation]', 'raw'),
                           ('[root.normalizedLocation, raw]', 'raw'),
                           ('["-f", root.normalizedLocation, 42]', '42')]:
            start = 31 + value.index(bad)
            self.check(main.replace('VALUE', value), string,
                       error=('type.array-element-conversion', 'cannot convert to',
                              (14, start, 14, start + len(bad))))

    def test_fresh_text_array_call(self):
        main = '''package probe
class Main {
    public static main() { Main().run("token", "raw") }
    addStages(Int[] entries, String[] bodies) {
        let n = bodies.count
        external js { console.log(#{n}); }
    }
    run(String token, native String raw) {
        addStages([1], VALUE)
    }
}
'''
        string = '''package flat
class String {
    public construct(native String text) { external js { console.log(#{text}); } }
}
'''
        for value, expected in [('[token]', 'token\n1\n'), ('["parent"]', 'token\nparent\n1\n'),
                                ('["first", "last"]', 'token\nfirst\nlast\n2\n')]:
            self.check(main.replace('VALUE', value), string, expected=expected)
        for value in ('[raw]', '["first", raw]', '[raw, "last"]', '[42]', '[null]'):
            self.check(main.replace('VALUE', value), string,
                       error=('type.call-no-match', "'addStages'", (9, 9, 9, 25 + len(value))))

    def test_aliases(self):
        self.check()

    def test_wrong_element(self):
        self.check(main=MAIN.replace('"-t"', '42'),
                   error=('type.array-element-conversion', 'Array element', (7, 49, 7, 51)))

    def test_positional_literal_before_label(self):
        source = MAIN.replace('Int: count = 0', 'String?: description = null').replace(
            'aliases: ["-t"]', '["-t"], description: "tool"')
        self.check(source)
        self.check(source.replace('"-t"', '42'),
                   error=('type.array-element-conversion', 'Array element', (7, 40, 7, 42)))
        self.check(source.replace('"tool"', 'true'),
                   error=('type.call-no-match', "'Option'", (7, 20, 7, 65)))

    def test_native_prefix_checks_elements_like_positional(self):
        for suffix in (', true', ', flag: true'):
            with self.subTest(suffix=suffix):
                source = '''package probe
class Batch {
    public construct(native_array Int[] items, Bool flag = false) {
        external js { console.log(#{items}.length, #{flag}); }
    }
}
class Main {
    public static main() {
        let empty = Batch(Int[]SUFFIX)
        let full = Batch([1, 2]SUFFIX)
    }
}
'''.replace('SUFFIX', suffix)
                self.check(source, expected='0 true\n2 true\n', declared=False)
                for bad in ('true', 'null'):
                    self.check(source.replace('[1, 2]', f'[{bad}]'),
                               error=('type.array-element-conversion', 'Array element', (10, 27, 10, 31)), declared=False)

    def test_named_unit_checkpoint(self):
        source = '''package probe
class Section {}
class Exception {}
class Assembler {
    public assemble(Section[] sections, String entry = "", checkpoint() = {}) -> Int {
        checkpoint()
        checkpoint()
        return 1
    }
}
class Main {
    public static main() {
        let section = Section()
        var Int checkpoints
        Assembler().assemble([section], "E", checkpoint: { checkpoints++ })
        let cancelled = Exception()
        try {
            Assembler().assemble([section], checkpoint: {
                checkpoints++
                if (checkpoints == 3) throw cancelled
            })
        } catch (Exception error) {
            external js { console.log(#{error} === #{cancelled}, #{checkpoints}); }
        }
    }
}
'''
        self.check(source, expected='true 3\n')
        self.check(source.replace('"E", checkpoint: { checkpoints++ }',
                                  'checkpoint: { checkpoints++ }, entry: "E"'), expected='true 3\n')
        self.check(source.replace('checkpoint() = {}', 'checkpoint() -> Bool = { true }'),
                   error=('type.call-no-match', "'assemble'", (15, 9, 15, 76)))

    def test_mixed_array_callback(self):
        source = '''package probe
class Main {
    public static main() { Main().run() }
    public take(Int[] items, f(Bool) -> Bool, Bool: silent = true, Int n = 0) -> Int => 99
    public take(Int[] items, f(Int) -> Int, Bool: silent = true, Int n = 0) -> Int {
        let size = f(items.count)
        external js { console.log(#{size}, #{silent}, #{n}); }
        return size + n
    }
    public run() {
        let silent = false
        let delta = 1
        take([1, 2], (i) => i + delta, silent: false, n: 4)
        let result = this.take([1], (i) => i + delta, silent, n: 5)
        this.take([1], (i) => i + delta, n: 6)
        let other = take([1], (i) => i + delta, silent: false, n: 7)
        external js { console.log(#{result}, #{other}); }
    }
}
'''
        self.check(source, expected='3 false 4\n2 false 5\n2 true 6\n2 false 7\n7 9\n')

    def test_required_label_in_callback(self):
        source = '''package probe
class Main {
    public static main() { Main().run() }
    public invoke(f(Int) -> Int) -> Int => f(4)
    public take(Int[] items, Bool: silent = true, Int n = 0) -> Int => items.count + n
    public run() {
        BODY
    }
}
'''
        for prefix in ('', 'let result = '):
            for owner in ('', 'this.'):
                body = prefix + 'invoke((i) => ' + owner + 'take([1], false, n: i))'
                col = 9 + body.index('false')
                with self.subTest(body=body):
                    self.check(source.replace('BODY', body),
                               error=('type.call-label-required', "'silent'", (7, col, 7, col + 5)))
