"""Default static overloads retain lexical getters in assertion chains."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package app
class Main {
    public static main() { Main().run() }
    public run() {
        let matcher = Matcher()
        let ordinary = Result()
        expect(matcher.partial).toBe(false)
        expect(ordinary.emitted).toBe(true)
    }
}
'''
MATCHER = '''package app
class Matcher extends Result { visible Bool partial => false }
'''
RESULT = '''package app
class Result {
    visible Bool emitted => true
    public generateNodes() => false
}
'''
TEST = '''package library
class Test<X> {
    public construct(visible X data) {}
    public toBe(X other, String? customMessage = null) => true {
        let actual = data
        external js { if (#{actual} !== #{other}) throw Error('failed'); console.log(#{actual}); }
    }
    public static expect<T>(T obj) => Test<T>(obj)
    public static expect(func()) => Test<func()>(func)
}
'''


class DefaultGetter(unittest.TestCase):
    def test_guarded_predicate_capture(self):
        box = """package app
class Box {
    public construct(visible Int value) {}
}
"""
        checks = """package app
class Checks<T> {
    public construct(visible T item) {}
    public all(f(T x) -> Bool) -> Bool { return f(item); }
}
"""
        direct = """package app
class Main {
    public static run(Box? source, predicate(Int x) -> Bool) -> Bool {
        let checks = Checks<testFunc(Int) -> Bool>(predicate)
        let input = source
        if (input == null) return false
        let ok = checks.all((check) => check(input.value))
        return ok
    }
    public static main() {
        let yes = Main.run(Box(7), (x) => x == 7)
        let no = Main.run(Box(8), (x) => x == 7)
        let absent = Main.run(null, (x) => true)
        external js { console.log(#{yes}, #{no}, #{absent}); }
    }
}
"""
        snapshot = direct.replace('let ok', 'let candidate = input.value\n        let ok').replace(
            'check(input.value)', 'check(candidate)')
        for source, span in [
            (direct, None), (snapshot, None),
            (direct.replace('all((check)', 'all(f: (check)'), None),
            (direct.replace('        let input = source', '').replace('input', 'source'), (60, 50, 65)),
            (direct.replace('let input', 'var input'), (59, 54, 69)),
            (direct.replace('        if (input == null) return false', ''), (59, 46, 61)),
            (direct.replace('input.value', 'true'), (52, 54, 67)),
            (direct.replace('input.value', ''), (48, 54, 66)),
        ]:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                files = [root / name for name in ('Box.flat', 'Checks.flat', 'Main.flat')]
                for path, text in zip(files, (box, checks, source)):
                    path.write_text(text)
                artifacts = []
                for order in (files, files[::-1]):
                    for previous in ([None, b'previous\x00\xff'] if span else [None]):
                        with tempfile.TemporaryDirectory(dir=root) as work:
                            out = Path(work, 'out.js')
                            if previous is not None:
                                out.write_bytes(previous)
                            result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'app/Main', '-o', out],
                                                    cwd=work, capture_output=True, text=True, timeout=60)
                            log = result.stdout + result.stderr
                            self.assertEqual(result.returncode, 1 if span else 0, log[-1000:])
                            report, = [json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line]
                            self.assertTrue(report['complete'])
                            self.assertFalse(report['cancelled'])
                            self.assertTrue(report['cleanupSettled'])
                            self.assertEqual(report['diagnosticCount'], int(bool(span)))
                            if not span:
                                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                                 'true false false\n')
                                artifacts.append(out.read_bytes())
                                continue
                            record, = report['records']
                            self.assertEqual(record['source'], str(files[-1]))
                            self.assertEqual(record['code'], 'type.call-no-match')
                            self.assertIn("'all'", record['message'])
                            end, first, last = span
                            self.assertEqual(record['range'], dict(startLine=7, startColumn=18, endLine=7, endColumn=end,
                                                                   startTokenIndex=first, endTokenIndex=last))
                            self.assertEqual(list(Path(work).iterdir()), [] if previous is None else [out])
                            if previous is not None:
                                self.assertEqual(out.read_bytes(), previous)
                if not span:
                    self.assertEqual(artifacts[0], artifacts[1])

    def test_optional_literal_contracts(self):
        primitive = Path(__file__).resolve().parents[2] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
        for owner, method, arguments in [('PrimitiveConstructorLiteral', 'adapt', 'syntax, value, type'),
                                         ('PrimitiveFloatingLiteralBinder', 'bind', 'syntax, null')]:
            text = (primitive / (owner + '.flat')).read_text()
            signature = next(line for line in text.splitlines() if f'public static {method}(' in line)
            fixture = {'Test': TEST, owner: f'package app\nclass {owner} {{\n{signature}\n    return null\n}}\n}}'}
            source = '''package app
class PrimitiveExpressionSyntax {}
class BoundExpression {}
class SemanticType {}
class Main {
    public static main() {
        let syntax = PrimitiveExpressionSyntax()
        let value = BoundExpression()
        let type = SemanticType()
        let result = CALL
        if (!result) { external js { console.log('no match'); } }
    }
}
'''.replace('CALL', f'{owner}.{method}({arguments})')
            self.check(source, fixture=fixture, expected='no match\n')

    def test_numeric_literal_constructors(self):
        source = '''package app
import flat/primitive/number/Byte
class Main {
    public static main() {
        let Object boxed = Byte(7)
        external js { if (#{boxed} == null) throw Error("missing wrapper"); }
    }
}
'''
        for name, values, invalid in [('Byte', (7, -128, 127), ('128', '-129', '7.0', '21474836480')),
                                      ('Short', (7, -32768, 32767), ('32768', '-32769')),
                                      ('Int', (7,), ()), ('Long', (7,), ()),
                                      ('Float', (7.5,), ()), ('Double', (7.5,), ())]:
            wrapper = f'package flat/primitive/number\nclass {name} {{ public construct(public {name} value) {{ external js {{ console.log(#{{value}}); }} }} }}'
            fixture = {'Test': TEST, name: wrapper}
            for value in values:
                with self.subTest(wrapper=name, value=value):
                    self.check(source.replace('Byte', name).replace('(7)', f'({value})'),
                               fixture=fixture, expected=f'{value}\n')
            for value in invalid:
                call = f'{name}({value})'
                self.check(source.replace('Byte', name).replace('(7)', f'({value})'),
                           (5, 28, 28 + len(call), 23, 27 + int(value.startswith('-'))), fixture=fixture)

        fixture = {'Test': TEST, 'Byte': 'package flat/primitive/number\nclass Byte { public construct(public Byte value) {} }'}
        self.check(source.replace('Byte(7)', 'Byte(3 + 4)'), (5, 28, 39, 23, 29), fixture=fixture)
        self.check(source.replace('let Object boxed = Byte(7)', 'let n = 7; let Object boxed = Byte(n)'),
                   (5, 39, 46, 28, 32), fixture=fixture)
        for first, second in [('Int', 'Byte'), ('Byte', 'Short')]:
            methods = [f'public construct({kind} n) {{ external js {{ console.log({i}); }} }}' for i, kind in enumerate((first, second), 1)]
            for order in (methods, methods[::-1]):
                wrapper = 'package app\nclass Pick { ' + ' '.join(order) + ' }'
                self.check(source.replace('import flat/primitive/number/Byte', '').replace('Byte', 'Pick'),
                           fixture={'Test': TEST, 'Pick': wrapper}, expected='1\n')

    def test_required_function_metadata(self):
        source = '''package app
class Main {
    public static lookup(Functions? functions, Int key) -> Entry? {
        if (!functions) { throw Missing() }
        return functions.firstWhere({ _.key == key })
    }
    public static invoke(Functions? functions, Int key) -> Int {
        let entry = lookup(functions, key)
        if (!entry) { throw Missing() }
        return entry.call()
    }
    public static main() {
        let functions = Functions(Entry(7))
        let result = invoke(functions, 7)
        external js { console.log(#{result}); }
        let missingType = Missing()
        try { invoke(null, 7) }
        catch (Object error) { external js { if (!(#{error} instanceof #{missingType}.constructor)) throw #{error}; console.log('no metadata'); } }
        try { invoke(functions, 8) }
        catch (Object error) { external js { if (!(#{error} instanceof #{missingType}.constructor)) throw #{error}; console.log('no match'); } }
    }
}
'''
        fixture = {'Test': TEST, 'Missing': 'package app\nclass Missing {}',
                   'Entry': 'package app\nclass Entry { public construct(visible Int key) {} public call() -> Int => 42 }',
                   'Functions': '''package app
class Functions {
    public construct(visible Entry item) {}
    public firstWhere(matches(Entry x) -> Bool) -> Entry? {
        if (matches(item)) { return item; }
        return null;
    }
}
'''}
        self.check(source, fixture=fixture, expected='42\nno metadata\nno match\n')
        self.check(source.replace('        if (!functions) { throw Missing() }\n', ''),
                   (4, 16, 25, 21, 22), fixture=fixture, code='type.call-receiver')
        self.check(source.replace('        if (!entry) { throw Missing() }\n', ''),
                   (9, 16, 28, 69, 74), fixture=fixture, code='semantic.primitive-expression')

    def test_metadata_presence_assertion(self):
        source = '''package app
import flat/meta/Class
import flat/datastruct/list/Array
class Main {
    public static main() {
        let Class[]? classes = Class.ALL
        expect(classes).toNotBe(null)
        expect(Class.ALL.count).toNotBe(0)
    }
}
'''
        fixture = {'Test': '''package library
class Test<X> {
    public construct(visible X data) {}
    public toNotBe(X other, String? customMessage = null) => true {
        let actual = data
        external js { if (#{actual} === #{other}) throw Error('unexpected equality'); console.log(#{actual} != null); }
    }
    public static expect<T>(T obj) => Test<T>(obj)
    public static expect(func()) => Test<func()>(func)
}
''', 'Array': '''package flat/datastruct/list
class Array<E> { public construct(native_array E[] data, visible Int count) {} }
''', 'Class': '''package flat/meta
import flat/datastruct/list/Array
class Class<T> { visible static lazy Class[] ALL => [Class<Int>()] }
'''}
        self.check(source, fixture=fixture, expected='true\ntrue\n')

        direct = source.replace('        let Class[]? classes = Class.ALL\n', '').replace('expect(classes)', 'expect(Class.ALL)')
        self.check(direct, (6, 9, 26, 25, 31), fixture=fixture)
        self.check(source.replace('toNotBe(0)', 'toNotBe(null)'), (8, 9, 32, 44, 52), fixture=fixture)

    def test_metadata_contract_literal(self):
        source = '''package app
import flat/meta/Class
import flat/datastruct/list/Array
class Main {
    public static main() {
        let base = Class<Int>()
        let derived = Class<Main>(base, [base])
        let count = derived.size()
        external js { console.log(#{count}); }
    }
}
'''
        fixture = {'Test': TEST,
                   'Array': '''package flat/datastruct/list
class Array<E> { public construct(native_array E[] values, visible Int count) {} }
''', 'Class': '''package flat/meta
import flat/datastruct/list/Array
class Class<T> {
    visible var Int count
    public construct() {}
    public construct(Class parent, Class[] contracts) { count = contracts.count; }
    public size() -> Int { return count; }
}
'''}
        self.check(source, fixture=fixture, expected='1\n')
        mixed = source.replace('[base]', '[base, Class<Bool>()]')
        self.check(mixed, fixture=fixture, expected='2\n')
        self.check(source.replace('[base]', '[Class<Bool>(), base]'), fixture=fixture, expected='2\n')
        exact = '    public pick(Class<Int>[] items) -> Int { return 1; }\n'
        bare = '    public pick(Class[] items) -> Int { return 2; }\n'
        for methods in (exact + bare, bare + exact):
            overload = source.replace('    public static main()', methods + '    public static main()').replace(
                'derived.size()', 'Main().pick([Class<Int>()])')
            self.check(overload, fixture=fixture, expected='1\n')
            self.check(overload.replace('pick([Class<Int>()])', 'pick([base, Class<Bool>()])'), fixture=fixture, expected='2\n')
        stored = source.replace('    public static main()',
                                '    public forward(Class<Int>[] items, Class<Int> base) -> Class<Main> { return Class<Main>(base, items); }\n    public static main()')
        self.check(stored, (5, 81, 105, 43, 52), fixture=fixture)
        for old, new in [('Class parent', 'Class<Bool> parent'), ('Class[] contracts', 'Class<Bool>[] contracts')]:
            with self.subTest(slot=new):
                self.check(source, (7, 23, 48, 37, 48), fixture=dict(fixture, Class=fixture['Class'].replace(old, new)))

    def test_nullable_metadata_callback(self):
        source = '''package app
class Main {
    public static main() {
        let instance = Main()
        let metadata = Metadata(Fields<Field>(Field()))
        let fields = metadata.fields
        if (!fields) { throw Missing() }
        let values = fields.map({ _.getValue(instance) })
        external js { console.log(#{values} === #{instance}); }
    }
}
'''
        fixture = {'Test': TEST, 'Missing': 'package app\nclass Missing {}',
                   'Field': 'package app\nclass Field { public getValue(Main obj) -> Main => obj }',
                   'Metadata': 'package app\nclass Metadata { public construct(visible Fields<Field>? fields) {} }',
                   'Fields': '''package app
class Fields<E> {
    public construct(visible E item) {}
    public map<Out>(func(E x, Int i, Fields<E> array) -> Out) -> Out { return func(item, 0, this); }
}
'''}
        self.check(source, fixture=fixture, expected='true\n')
        unsafe = source.replace('        if (!fields) { throw Missing() }\n', '').replace('fields.map', 'metadata.fields.map')
        for callback in ('{ _.getValue(instance) }', '(field) => field.getValue(instance)'):
            self.check(unsafe.replace('{ _.getValue(instance) }', callback), (7, 22, 37, 41, 44),
                       fixture=fixture, code='type.call-receiver')

    def test_nested_callback_result(self):
        source = '''package app
import flat/datastruct/list/Array
class Main {
    public static main() {
        let values = Array<Int>()
        let mapped = values.flatMap({ let result = Array<Main>(); return result; })
        let size = mapped.size()
        external js { console.log(#{size}); }
    }
}
'''
        fixture = {'Test': TEST, 'Array': '''package flat/datastruct/list
class Array<E> {
    public construct() {}
    public size() -> Int { return 42; }
    public flatMap<Out>(f(E x, Int i, Array<E> owner) -> Out[]) -> Out[] { return f(null, 0, this); }
}
'''}
        self.check(source, fixture=fixture, expected='42\n')
        self.check(source.replace('{ let result = Array<Main>(); return result; }',
                                  '(arg) => { Array<Main>() }'), fixture=fixture, expected='42\n')
        other = dict(fixture, Other='package app\nclass Other<E> {}')
        self.check(source.replace('Array<Main>()', 'Other<Main>()'), (6, 22, 84, 31, 51), fixture=other)
        self.check(source.replace('values.flatMap(', 'values.flatMap<Int>('), (6, 22, 89, 31, 54), fixture=fixture)

    def test_applied_chain_array(self):
        source = '''package app
import flat/datastruct/list/Array
class Main {
    public static main() {
        let value = Array<String>():addAll(["first", "last"])
        let size = value.count
        external js { console.log(#{size}); }
    }
}
'''
        fixture = {'Test': TEST,
                   'String': 'package flat\nclass String { public construct(visible native String text) {} }',
                   'Array': '''package flat/datastruct/list
class Array<E> {
    visible var Int count
    public construct() {}
    public construct(native_array E[] data, Int size) { count = size; }
    public addAll(E[] values) -> E[] { count = values.count; return values; }
}
'''}
        self.check(source, fixture=fixture, expected='2\n')
        self.check(source.replace('"last"', 'false'), (5, 54, 59, 34, 35), fixture=fixture,
                   code='type.array-element-conversion')

    def test_complete_named_layer_arrays(self):
        source = '''package app
import flat/datastruct/list/Array
class Main {
    public static main() {
        let fixture = Fixture()
        var Int count = fixture.lookup(locals: [fixture.layer([1])], parameters: fixture.layer([2]), imports: [fixture.layer([3]), fixture.layer([4])])
        external js { console.log(#{count}); }
    }
}
'''
        fixture = {'Test': TEST,
                   'Array': 'package flat/datastruct/list\nclass Array<E> { visible Int count = 0; public construct() {} public construct(native_array E[] data, Int size) { count = size; } }',
                   'Fixture': '''package app
import flat/datastruct/list/Array
class Layer {}
class Fixture {
    public layer(Int[] values) -> Layer { return Layer() }
    public lookup(Layer[] locals = Layer[], Layer? parameters = null, Layer[] imports = Layer[]) -> Int {
        if (!parameters) return 0
        return locals.count + imports.count
    }
}
'''}
        self.check(source, fixture=fixture, expected='3\n')
        ordered = source.replace('locals: [fixture.layer([1])], parameters: fixture.layer([2]), imports: [fixture.layer([3]), fixture.layer([4])]',
                                 'imports: [fixture.mark(3), fixture.mark(4)], parameters: fixture.mark(2), locals: [fixture.mark(1)]')
        effects = fixture['Fixture'].replace('    public layer', '''    public mark(Int n) -> Layer { external js { console.log(#{n}); } return Layer() }
    public layer''')
        self.check(ordered, fixture=dict(fixture, Fixture=effects), expected='3\n4\n2\n1\n3\n')
        self.check(source.replace('fixture.layer([4])', 'false'), (6, 132, 137, 69, 70),
                   fixture=fixture, code='type.array-element-conversion')
        raw = source.replace('locals: [fixture.layer([1])]', 'locals: raw').replace(
            'var Int count', 'native_array Layer[] raw = [fixture.layer([1])]\n        var Int count')
        self.check(raw, (7, 25, 135, 45, 86), fixture=fixture)

    def test_named_default_array_overload(self):
        source = '''package app
class Main {
    public static main() {
        expect(" abx".indexOf([' ', 'a', 'b'], invert: true)).toBe(3)
    }
}
'''
        fixture = {'Test': TEST,
                   'Array': 'package flat/datastruct/list\nclass Array<E> { public construct(native_array E[] data, visible Int count) {} }',
                   'String': '''package flat
import flat/datastruct/list
class String {
    public construct(visible native String text) {}
    public indexOf(Char search, Int start = 0, Bool: invert = false) -> Int { return -1; }
    public indexOf(Char[] searches, Int start = 0, Bool: invert = false) -> Int { return searches.count + start; }
}
'''}
        self.check(source, fixture=fixture, expected='3\n')
        reordered = source.replace("indexOf([' ', 'a', 'b'], invert: true)", "indexOf(invert: true, searches: [' ', 'a', 'b'])")
        self.check(reordered, fixture=fixture, expected="3\n")
        self.check(source.replace('true', '1'), (4, 9, 59, 11, 30), fixture=fixture)

        literal = "[' ', 'a', 'b']"
        nullable = dict(fixture, String=fixture['String'].replace('Char[] searches', 'Char[]? searches')
                        .replace('return searches.count', 'if (!searches) return -2; return searches.count'))
        self.check(source, fixture=nullable, expected='3\n')
        self.check(reordered, fixture=nullable, expected='3\n')
        empty = dict(nullable, Array='''package flat/datastruct/list
class Array<E> { public construct(visible Int count = 0) {} }''')
        self.check(source.replace(literal, 'Char[]').replace('toBe(3)', 'toBe(0)'), fixture=empty, expected='0\n')
        self.check(source.replace(literal, '[]'), (4, 32, 33, 18, 19), fixture=fixture,
                   code='invalid-expression-syntax')

        direct = source.replace('expect(', 'let result = ').replace(
            ').toBe(3)', '\n        external js { console.log(#{result}); }')
        ordered = direct.replace('    public static main()', '''    public static flag() -> Bool { external js { console.log(1); } return true; }
    public static mark(Int n) -> Char { external js { console.log(#{n}); } return 'a'; }
    public static main()''').replace(literal + ', invert: true', 'invert: flag(), searches: [mark(2), mark(3)]')
        self.check(ordered, fixture=nullable, expected='1\n2\n3\n2\n')
        # The first array overload cannot bind these elements. The second needs
        # declared String storage, not the native type inferred from the literal.
        strings = nullable['String'].replace('Char search,', 'Bool[] search,').replace('Char[]?', 'String[]?')
        self.check(direct.replace(literal, '["ab", "x"]'), fixture=dict(nullable, String=strings), expected='2\n')
        self.check(direct.replace("'a'", 'false'), (4, 43, 48, 21, 22), fixture=nullable,
                   code='type.array-element-conversion')
        self.check(direct.replace(literal, '[false]'), (4, 38, 43, 19, 20), fixture=nullable,
                   code='type.array-element-conversion')
        raw = direct.replace(literal, 'raw').replace('let result', "native_array Char[] raw = ['a']\n        let result")
        self.check(raw, (5, 22, 55, 23, 33), fixture=nullable)
        reified = dict(nullable, Array=fixture['Array'].replace('Array<E>', 'Array<reified E>'))
        self.check(direct, (4, 37, 52, 18, 25), fixture=reified, code='binding.reified-argument')
        bounded = dict(nullable, Array=fixture['Array'].replace('Array<E>', 'Array<reified E extends Node>'),
                       Node='package flat/datastruct/list\nclass Node {}')
        self.check(direct, (4, 37, 52, 18, 25), fixture=bounded, code='binding.class-bound')
        ambiguous = nullable['String'].replace('Char search,', 'Char[]? search,').replace(
            'invert = false) -> Int { return -1', 'invert = false, Int extra = 1) -> Int { return -1')
        self.check(direct, (4, 22, 67, 14, 30), fixture=dict(nullable, String=ambiguous),
                   code='type.call-ambiguous')

    def test_array_interface(self):
        main = '''package app
import flat/datastruct/list/List
class Main {
    public parse(List<String> keys) { let result = keys.probe(); external js { console.log(#{result}); } }
    public static main() {
        let cli = Main()
        if (true) cli.parse(["-t", "es6"])
    }
}
'''
        fixture = {
            'List': 'package flat/datastruct/list\ntrait List<T> { public probe() -> Int }',
            'Array': ('package flat/datastruct/list\nclass Array<E> implements List<E> '
                      '{ public construct(native_array E[] data, visible Int n) {} public probe() -> Int { return n; } }'),
            'Test': TEST,
            'String': 'package flat\nclass String { public construct(visible native String text) {} }',
        }
        self.check(main, fixture=fixture, expected='2\n')
        returned = main.replace('    public static main()',
                                '    public keys() -> List<String> { return ["-t", "es6"]; }\n    public static main()')
        self.check(returned.replace('cli.parse(["-t", "es6"])', 'cli.parse(cli.keys())'), fixture=fixture, expected='2\n')
        constructed = main.replace('    public parse', '    public construct(List<String> keys) { parse(keys); }\n    public parse')
        self.check(constructed.replace('let cli = Main()\n        if (true) cli.parse', 'let cli = Main'),
                   fixture=fixture, expected='2\n')
        self.check(main.replace('"es6"', 'false'), (7, 36, 41, 61, 62), fixture=fixture,
                   code='type.array-element-conversion')
        unrelated = dict(fixture, Array=fixture['Array'].replace(' implements List<E>', ''))
        self.check(main, (7, 19, 22, 54, 55), fixture=unrelated)

        raw = main.replace('    public static main()',
                           '    public forward(native_array String[] raw) { parse(raw); }\n    public static main()')
        self.check(raw, (5, 49, 59, 48, 52), fixture=fixture)
        unimplemented = dict(fixture, Array=fixture['Array'].replace('public probe() -> Int { return n; }', ''))
        self.check(main, (7, 19, 22, 54, 55), fixture=unimplemented)
        missing = dict(fixture, Array=fixture['Array'].replace('native_array E[] data, ', ''))
        self.check(main, (7, 29, 42, 58, 63), fixture=missing)

    def test_reified_array_interface(self):
        main = '''package app
import flat/datastruct/list
import flat/datastruct/list/Node
class Main {
    public items() -> List<Node> { return [Node()]; }
    public static main() {
        let result = Main().items().probe()
        external js { console.log(#{result}); }
    }
}
'''
        package = 'package flat/datastruct/list\n'
        fixture = {
            'List': package + 'trait List<T> { public probe() -> Int }',
            'Node': package + 'class Node {}',
            'Other': package + 'class Other {}',
            'Class': package + 'class Class {}',
            'Array': package + '''class Array<reified E extends Node> implements List<E> {
    public construct(native_array E[] data, visible Int n) {
        let actual = E.class
        let expected = Node.class
        external js { console.log(#{actual} === #{expected}); }
    }
    public probe() -> Int { return n; }
}''',
            'Test': TEST,
        }
        self.check(main, fixture=fixture, expected='true\n1\n')
        for element, value, literal, explicit in [
                ('Int', '1', (5, 42, 45, 30, 33), (5, 42, 60, 30, 41)),
                ('Other', 'Other()', (5, 44, 53, 30, 35), (5, 44, 70, 30, 43))]:
            invalid = main.replace('/Node', '/Other').replace('List<Node>', f'List<{element}>')
            invalid = invalid.replace('Node()', value)
            constructed = invalid.replace(f'[{value}]', f'Array<{element}>([{value}], 1)')
            self.check(constructed, explicit, fixture=fixture, code='binding.class-bound')
            self.check(invalid, literal, fixture=fixture, code='binding.class-bound')
        unbounded = dict(fixture, Array=fixture['Array'].replace(' extends Node', ''))
        primitive = main.replace('List<Node>', 'List<Int>').replace('Node()', '1')
        self.check(primitive, (5, 42, 45, 30, 33), fixture=unbounded, code='binding.reified-argument')

    def test_forwarded_array_argument(self):
        main = '''package app
import flat/datastruct/list
class Main {
    public static main() {
        let a = Factory<Leaf>().send(Sink<Leaf>(), Leaf())
        let b = Factory<Node>().send(Sink<Node>(), Node())
        external js { console.log(#{a}, #{b}); }
    }
}
'''
        package = 'package flat/datastruct/list\n'
        factory = package + '''class Factory<reified T extends Node> {
    public send(Sink<T> sink, T item) -> Int { return sink.consume([item]); }
}'''
        fixture = {
            'Factory': factory,
            'Sink': package + 'class Sink<U> { public consume(List<U> items) -> Int { return items.probe(); } }',
            'List': package + 'trait List<T> { public probe() -> Int }',
            'Node': package + 'class Node {}',
            'Leaf': package + 'class Leaf extends Node {}',
            'Class': package + 'class Class {}',
            'Array': package + '''class Array<reified E extends Node> implements List<E> {
    public construct(native_array E[] data, visible Int n) {
        let actual = E.class
        let leaf = Leaf.class
        let node = Node.class
        external js { console.log(#{actual} === #{leaf}, #{actual} === #{node}); }
    }
    public probe() -> Int { return n; }
}''',
            'Test': TEST,
        }
        structured = factory.replace('return sink.consume([item]);', 'let result = sink.consume([item]); return result;')
        overloaded = fixture['Sink'].replace('class Sink<U> {', 'class Sink<U> { public consume(Bool other) -> Int { return 0; }')
        returned = factory.replace('return sink.consume', 'let n = 0; return sink.consume')
        for body, sink, column, offset in [(factory, fixture['Sink'], 68, 0),
                                           (structured, overloaded, 74, 2), (returned, overloaded, 79, 5)]:
            variant = dict(fixture, Factory=body, Sink=sink)
            self.check(main, fixture=variant, expected='true false\nfalse true\n1 1\n')
            for declaration, code, start in [('T', 'binding.reified-argument', 32),
                                             ('reified T', 'binding.class-bound', 33)]:
                invalid = body.replace('reified T extends Node', declaration)
                span = (3, column, column + 6, start + offset, start + offset + 3)
                self.check(main, span, fixture=dict(variant, Factory=invalid), code=code, error_source='Factory')

    def test_callback_implicit_interpolation(self):
        source = '''package app
class Main {
    public static main() { Main().run() }
    public run() {
        let items = Items()
        items.forEach({ Console.log("#_") })
    }
}
'''
        fixture = {
            'Items': 'package app\nclass Items { public forEach(func(Int x, Int i)) { func(42, 7) } }',
            'Console': '''package app
class Console { public static log(String text) { external js { console.log(#{text.text}); } } }''',
            'String': 'package flat\nclass String { public construct(visible native String text) {} }',
            'Test': TEST,
        }
        self.check(source, fixture=fixture, expected='42\n')
        self.check(source.replace('#_', '#_:#_:#_'), (6, 9, 51, 30, 43), fixture=fixture)

    def test_callback_property_read(self):
        source = '''package app
class Main {
    public static main() { Main().run() }
    public run() {
        let interval = Interval()
        expect({ interval.hours })
    }
}
'''
        fixture = {
            'Interval': '''package app
class Interval {
    visible Int hours { get {
        external js { console.log('read'); }
        return 3
    } }
}''',
            'Test': TEST.replace('=> Test<func()>(func)', '{ func() }'),
        }
        self.check(source, fixture=fixture, expected='read\n')
        self.check(source.replace('hours', 'absent'), (6, 9, 36, 30, 38), fixture=fixture)

    def test_callback_static_priority(self):
        source = '''package app
class Main {
    public static main() {
        let reader = Reader()
        let field = reader.fieldCase()
        let exact = reader.privateCase()
        external js { console.log(#{field}, #{exact}); }
    }
}
'''
        fixture = {
            'Reader': '''package app
class Reader {
    Maker Factory = Maker()
    private static pick(Int value) -> Int => 1
    public static pick(Int? value) -> Int => 2
    public fieldCase() -> Bool => Check.run({ Factory.create() == 1 })
    public privateCase() -> Bool => Check.run({ Reader.pick(1) == 1 })
}
''',
            'Maker': 'package app\nclass Maker { public create() -> Int => 1 }',
            'Factory': 'package app\nclass Factory { public static create() -> Int => 2 }',
            'Check': 'package app\nclass Check { public static run(action() -> Bool) -> Bool => action() }',
            'Test': 'package library\nclass Test {}',
        }
        self.check(source, fixture=fixture, expected='true true\n')
        reader = fixture['Reader']
        nested = reader.replace('Factory.create() == 1', 'Check.run({ Factory.create() == 1 })')
        self.check(source, fixture={**fixture, 'Reader': nested}, expected='true true\n')
        # Outside Reader only the public nullable overload participates.
        outside = source.replace('reader.privateCase()', 'Check.run({ Reader.pick(1) == 2 })')
        self.check(outside, fixture=fixture, expected='true true\n')
        # An incompatible lexical receiver must not fall through to the static factory.
        shadow = reader.replace('Maker Factory = Maker()', 'Int Factory = 1')
        self.check(source, (6, 47, 54, 44, 45), error_source='Reader', fixture={**fixture, 'Reader': shadow})
        self.check(source, (7, 49, 66, 67, 73), error_source='Reader',
                   fixture={**fixture, 'Reader': reader.replace('pick(1)', 'pick(true)')})

    def test_callback_static_factory(self):
        source = '''package app
class Main {
    public static main() { Main().run() }
    public run() {
        expect({ Interval.create(DateTime(year: 5), DateTime(year: 4)) })
    }
}
'''
        fixture = {
            'DateTime': '''package app
class DateTime {
    public construct(Int: year = 0) { external js { console.log(#{year}); } }
}''',
            'Interval': '''package app
class Interval {
    public static create(DateTime? start = null, DateTime? end = null) -> Interval {
        external js { console.log(#{start} != null, #{end} != null); }
        return Interval()
    }
}''',
            'Test': TEST.replace('=> Test<func()>(func)', '{ func() }'),
        }
        self.check(source, fixture=fixture, expected='5\n4\ntrue true\n')
        self.check(source, (5, 9, 74, 24, 47),
                   fixture={**fixture, 'Interval': fixture['Interval'].replace('public static', 'private static')})
        suppressed = source.replace('DateTime(year: 4))', 'DateTime(year: 4))$')
        self.check(suppressed, fixture=fixture, expected='5\n4\ntrue true\n')
        ordinary = suppressed.replace('expect({ ', '').replace('$ })', '$')
        self.check(ordinary, fixture=fixture, expected='5\n4\ntrue true\n')
        self.check(suppressed, (5, 9, 75, 24, 48),
                   fixture={**fixture, 'Interval': fixture['Interval'].replace('public static', 'private static')})
        self.check(suppressed.replace('$', '$$'), (5, 71, 72, 45, 46),
                   fixture=fixture, code='invalid-expression-syntax')
        for call, end, last in [('Interval.create(start: null)', 49, 37),
                                ('Interval.create<Int>()', 43, 37)]:
            with self.subTest(call=call):
                self.check(source.replace('Interval.create(DateTime(year: 5), DateTime(year: 4))', call),
                           (5, 9, end, 24, last), fixture=fixture)
        self.check(source.replace('DateTime(year: 4)', 'false'), (5, 9, 62, 24, 42), fixture=fixture)

    def test_nested_named_constructor_callback(self):
        source = '''package app
class Main {
    public static main() { Main().run() }
    public run() {
        expect({ Interval(null, DateTime(year: 5)) })
    }
}
'''
        fixture = {
            'DateTime': '''package app
class DateTime {
    public construct(Int: year = 0, Int: month = 1) {
        external js { console.log(#{year}, #{month}); }
    }
}''',
            'Interval': '''package app
class Interval {
    public construct(DateTime? start, DateTime? end) {
        external js { console.log(#{start} == null, #{end} != null); }
    }
}''',
            'Test': TEST.replace('=> Test<func()>(func)', '{ func() }'),
        }
        self.check(source, fixture=fixture, expected='5 1\ntrue true\n')
        self.check(source.replace('year: 5', 'year: false'), (5, 9, 58, 24, 40), fixture=fixture)

    def test_callback_array_interface(self):
        source = """package app
import flat/datastruct/list/List
class Main {
    public parse(List<String> args) { external js { console.log(#{args}.length); } }
    public static main() { Main().run() }
    public run() {
        let cli = Main()
        expect({ cli.parse(["-t"]) })
    }
}
"""
        fixture = {
            'List': 'package flat/datastruct/list\ntrait List<T> {}',
            'Array': ('package flat/datastruct/list\nclass Array<E> implements List<E> '
                      '{ public construct(native_array E[] data, Int n) {} }'),
            'Test': TEST.replace('=> Test<func()>(func)', '{ func() }'),
            'String': 'package flat\nclass String { public construct(visible native String text) {} }',
        }
        self.check(source, fixture=fixture, expected='1\n')
        self.check(source.replace('"-t"', 'true'), (8, 9, 38, 54, 67), fixture=fixture)

    def test_inherited_collection_return(self):
        main = """package app
import flat/datastruct/list/Sequence
class Main {
    public static read() -> Sequence<Int> { return [2, 3]; }
    public static main() {
        let values = read()
        let size = values.size()
        external js { console.log(#{size}); }
    }
}
"""
        package = 'package flat/datastruct/list\n'
        fixture = {
            'Test': TEST,
            'Sequence': package + 'trait Sequence<E> { public size() -> Int }',
            'Pair': package + 'trait Pair<Left,Right> implements Sequence<Right> { public size() -> Int }',
            'Array': package + ('class Array<E> implements Pair<E,E> { '
                                'public construct(native_array E[] data, visible Int n) {} '
                                'public size() -> Int { return n; } }'),
        }
        remapped = dict(fixture, Array=fixture['Array'].replace('Pair<E,E>', 'Pair<Bool,E>'))
        self.check(main, fixture=remapped, expected='2\n')
        diamond = dict(remapped, Left=package + 'trait Left<T> implements Sequence<T> {}',
                       Right=package + 'trait Right<T> implements Sequence<T> {}',
                       Pair=package + 'trait Pair<X,Y> implements Left<Y>, Right<Y> { public size() -> Int }')
        self.check(main, fixture=diamond, expected='2\n')
        wrong = dict(fixture, Array=fixture['Array'].replace('Pair<E,E>', 'Pair<E,Bool>'))
        self.check(main, (4, 52, 58, 25, 30), fixture=wrong, code='type.primitive-conversion')
        incompatible = dict(fixture, Sequence=fixture['Sequence'].replace('Int', 'Bool'))
        self.check(main, (2, 97, 131, 34, 45), fixture=incompatible,
                   code='type.interface-result', error_source='Array')
        ambiguous = dict(fixture, Other=fixture['Sequence'].replace('Sequence', 'Other'),
                         Pair=fixture['Pair'].replace('Sequence<Right>', 'Sequence<Right>, Other<Right>'))
        self.check(main, (2, 97, 131, 34, 45), fixture=ambiguous,
                   code='type.interface-ambiguous', error_source='Array')
        no_constructor = dict(fixture, Array=package + 'class Array<E> implements Pair<E,E> { size() -> Int { return 0; } }',
                              Pair=fixture['Pair'].replace('public ', ''), Sequence=fixture['Sequence'].replace('public ', ''))
        self.check(main, (4, 52, 58, 25, 30), fixture=no_constructor)
        self.check(main, fixture=fixture, expected='2\n')
        self.check(main.replace('2, 3', '2, false'), (4, 56, 61, 28, 29), fixture=fixture,
                   code='type.array-element-conversion')
        raw = main.replace('read()', 'read(native_array Int[] raw)', 1).replace('[2, 3]', 'raw')
        self.check(raw.replace('values = read()', 'values = read([2, 3])'), (4, 74, 77, 30, 31),
                   fixture=fixture, code='type.return')
        missing = dict(fixture, Array=fixture['Array'].replace('native_array E[] data, ', ''))
        self.check(main, (4, 52, 58, 25, 30), fixture=missing)

    def test_array_parent_and_parameter_dispatch(self):
        main = """package app
import flat/datastruct/list/List
class Main {
    public parse(List<Int> keys) { let result = keys.probe(5); external js { console.log(#{result}); } }
    public static main() {
        let cli = Main()
        if (true) cli.parse([1, 2])
    }
}
"""
        fixture = {
            'Iterable': 'package flat/datastruct/list\ntrait Iterable<T> { public size() -> Int }',
            'List': 'package flat/datastruct/list\ntrait List<T> implements Iterable<T> { public probe(T value) -> Int }',
            'Array': ('package flat/datastruct/list\nclass Array<E> implements List<E> '
                      '{ public construct(native_array E[] data, visible Int n) {} public size() -> Int { return n; } '
                      'public probe(E value) -> Int { return n; } }'),
            'Test': TEST,
        }
        self.check(main, fixture=fixture, expected='2\n')
        self.check(main.replace('keys.probe(5)', 'keys.size()'), fixture=fixture, expected='2\n')
        for change in ('public size() -> Int { return n; }', 'public probe(E value) -> Int { return n; }'):
            invalid = dict(fixture, Array=fixture['Array'].replace(change, ''))
            self.check(main, (7, 19, 22, 55, 56), fixture=invalid)
        private = dict(fixture, Array=fixture['Array'].replace('public probe', 'private probe'))
        self.check(main, (2, 130, 173, 43, 56), fixture=private,
                   code='type.interface-visibility', error_source='Array')
        mismatch = dict(fixture, Array=fixture['Array'].replace('probe(E value)', 'probe(Bool value)'))
        self.check(main, (7, 19, 22, 55, 56), fixture=mismatch)

    def test_array_lazy_parameter_dispatch(self):
        main = """package app
import flat/datastruct/list/List
class Main {
    public static main() {
        let cli = Main()
        if (true) cli.parse([1, 2])
    }
    public mark(Int n) -> Int {
        external js { console.log(#{n}); }
        return n
    }
    public parse(List<Int> keys) {
        keys.probe(mark(1), mark(2), mark(3))
        keys.probe(mark(4), mark(5), mark(6))
    }
}
"""
        fixture = {
            'List': ('package flat/datastruct/list\ntrait List<T> { '
                     'public probe(Int first, lazy T value, Int last) -> Int }'),
            'Array': '''package flat/datastruct/list
class Array<E> implements List<E> {
    public construct(native_array E[] data, visible Int n) {}
    public probe(Int first, lazy E value, Int last) -> Int {
        if (first == 1) return last
        let a = value
        let b = value
        external js { console.log(#{a}, #{b}); }
        return last
    }
}
''',
            'Test': TEST,
        }
        self.check(main, fixture=fixture, expected='1\n3\n4\n6\n5\n5\n5 5\n')
        eager = fixture['Array'].replace('lazy E value', 'E value')
        self.check(main, (6, 19, 22, 29, 30), fixture=dict(fixture, Array=eager))

    def test_array_generic_callback_dispatch(self):
        main = """package app
import flat/datastruct/list/List
class Main {
    public number() -> Int { return 4; }
    public parse(List<Int> keys) { let mapped = keys.map<Main>((x, i, owner) => Main()); let result = mapped.number(); external js { console.log(#{result}); } }
    public static main() {
        let cli = Main()
        if (true) cli.parse([1, 2])
    }
}
"""
        fixture = {
            'List': ('package flat/datastruct/list\ntrait List<T> { '
                     'public map<Out>(f(T x, Int i, List<T> owner) -> Out) -> Out }'),
            'Array': ('package flat/datastruct/list\nclass Array<E> implements List<E> { '
                      'public construct(visible native_array E[] data, Int n) {} '
                      'public map<R>(f(E x, Int i, Array<E> owner) -> R) -> R { return f(data[0], 0, this); } }'),
            'Test': TEST,
        }
        self.check(main, fixture=fixture, expected='4\n')

        for old, new in [('Int i', 'Bool i'), ('Array<E> owner', 'Array<R> owner'),
                         ('-> R) -> R', '-> E) -> E')]:
            with self.subTest(change=new):
                invalid = fixture['Array'].replace(old, new).replace('return f(data[0], 0, this);', 'return null;')
                self.check(main, (8, 19, 22, 88, 89), fixture=dict(fixture, Array=invalid))

    def test_nullable_indexed_metadata(self):
        source = '''package app
class Main {
    public static main() {
        let instance = Main()
        let metadata = Metadata([Field(), Field()])
        let fields = metadata.fields
        if (!fields) { throw Missing() }
        fields[0].setValue(instance, 11)
        fields[1].setValue(instance, 22)
        let a = fields[0].value
        let b = fields[1].value
        external js { console.log(#{a}, #{b}); }
    }
}
'''
        fixture = {'Test': TEST, 'Missing': 'package app\nclass Missing {}',
                   'Field': '''package app
class Field {
    visible var Int value
    public setValue(Main obj, Int next) { value = next; }
}
''', 'Metadata': '''package app
import flat/datastruct/list/Array
class Metadata { public construct(visible Field[]? fields) {} }
''', 'Array': '''package flat/datastruct/list
class Array<E> {
    public construct(visible native_array E[] data, visible Int count) {}
    this[Int index] -> E { get { return data[index]; } }
}
'''}
        self.check(source, fixture=fixture, expected='11 22\n')
        unsafe = source.replace('        if (!fields) { throw Missing() }\n', '')
        self.check(unsafe, (7, 9, 15, 38, 39), fixture=fixture, code='type.array-receiver')
        self.check(unsafe.replace('fields[0]', 'metadata.fields[0]', 1),
                   (7, 9, 24, 38, 41), fixture=fixture, code='type.array-receiver')

    def test_indexed_argument(self):
        source = """package app
class Main {
    public static main() { Main().run() }
    public run() {
        let matcher = Matcher()
        expect(matcher["-t"]).toBe(null)
    }
}
"""
        fixture = {'Matcher': 'package app\nclass Matcher { this[String key] -> Matcher? { get { return null } } }',
                   'Test': TEST,
                   'String': 'package flat\nclass String { public construct(visible native String text) {} }'}
        self.check(source, fixture=fixture, expected='null\n')
        self.check(source.replace('"-t"', 'true'), (6, 9, 30, 30, 37), fixture=fixture)

        nested = source.replace('matcher["-t"]).toBe(null)', 'true == (matcher["-t"] == null)).toBe(true)')
        self.check(nested, fixture=fixture, expected='true\n')
        self.check(nested.replace('"-t"', 'true'), (6, 9, 48, 30, 43), fixture=fixture)

    def check(self, source=MAIN, span=None, *, fixture=None, expected='false\ntrue\n', code='type.call-no-match', error_source='Main'):
        with tempfile.TemporaryDirectory() as tmp:
            sources = {'Main': source, **(fixture or {'Matcher': MATCHER, 'Result': RESULT, 'Test': TEST})}
            files = [Path(tmp, name + '.flat') for name in sources]
            for path, text in zip(files, sources.values()):
                path.write_text(text)
            for index, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{index}.js')
                    result = subprocess.run(['node', CLI, *order, '-default-static-import', 'library/Test',
                                             '-target', 'es6', '-main', 'app/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if span is None:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(Path(record['source']).resolve(), Path(tmp, error_source + '.flat').resolve())
                    self.assertEqual(record['code'], code)
                    line, column, end, first, last = span
                    self.assertEqual(record['range'], dict(startLine=line, startColumn=column, endLine=line,
                                                          endColumn=end, startTokenIndex=first, endTokenIndex=last))

    def test_relational_contains(self):
        source = '''package app
class Main {
    public static main() {
        let valid = Result("prefix flatS suffix")
        let wrapper = Wrapper("S")
        expect(valid.emitted).toBe(true)
        expect(valid.requireCode().contains("prefix " +
            Mangler.mangle(wrapper.value) + " suffix")).toBe(true)
    }
}
class Wrapper { public construct(visible String value) {} }
class Mangler { public static mangle(String value) -> String => "flat" + value }
class Result {
    public construct(visible String? code) {}
    visible Bool emitted => code != null
    public requireCode() -> String {
        let text = code
        if (text != null) return text
        throw Exception("missing code")
    }
}
class Exception { public construct(String message) {} }
'''
        text = '''package flat
import flat/operators/PlusOperator
class String implements PlusOperator<String, String> {
    public construct(visible native String text) {}
    public plus(String other) -> String {
        native var String result
        external js { #{result} = #{text} + #{other.text}; }
        return String(result)
    }
    public contains(Char search) => indexOf(search) >= 0
    public contains(String search) => indexOf(search) >= 0
    public indexOf(Char search) -> Int => -1
    public indexOf(String search) -> Int {
        var Int found = -1
        external js { #{found} = #{text}.indexOf(#{search.text}); }
        return found
    }
}
'''
        fixture = {'Test': TEST, 'String': text, 'PlusOperator':
                   'package flat/operators\ntrait PlusOperator<In, Out> { public plus(In other) -> Out }'}
        self.check(source, fixture=fixture, expected='true\ntrue\n')
        prefix, suffix = source.split('        expect(valid.requireCode()', 1)
        for call, span in [('valid.code.contains("flatS")', (7, 19, 29, 39, 42)),
                           ('valid.requireCode().contains(wrapper)', (7, 19, 24, 39, 40))]:
            self.check(prefix + '        let hit = ' + call + '\n    }' + suffix.split('\n    }', 1)[1],
                       span, fixture=fixture)

    def test_relational_contract(self):
        source = '''package app
class Main {
    public static main() {
        expect(Probe().ready(3)).toBe(true)
        expect(Probe().ready(2)).toBe(false)
    }
}
'''
        probe = '''package app
import flat/operators/GreaterThanOrEqualToOperator
class Probe implements GreaterThanOrEqualToOperator<Int> {
    public ready(Int n) => this >= n
    public greaterThanOrEqualTo(Int n) -> Bool => n == 3
}
'''
        fixture = {'Test': TEST, 'Probe': probe, 'GreaterThanOrEqualToOperator':
                   'package flat/operators\ntrait GreaterThanOrEqualToOperator<In> { public greaterThanOrEqualTo(In another) -> Bool }'}
        self.check(source, fixture=fixture, expected='true\nfalse\n')
        self.check(source, (4, 28, 41, 23, 26), error_source='Probe',
                   fixture={**fixture, 'Probe': probe.replace('this >= n', 'this >= false')})

    def test_parser_last_match(self):
        parser = Path(__file__).resolve().parents[2] / 'Parser-Core/src/flat/parser/ParserBase.flat'
        field = next(line for line in parser.read_text().splitlines() if ' var TokenMatch' in line and ' lastMatch' in line)
        fixture = {'Test': TEST, 'TokenMatch': 'package app\nclass TokenMatch { visible Int id = 7 }',
                   'ParserBase': 'package app\nclass ParserBase {\n' + field + '\n}',
                   'ImportParser': 'package app\nclass ImportParser extends ParserBase {}'}
        source = '''package app
class Main {
    public static main() {
        let parser = ImportParser()
        expect(parser.lastMatch).toBe(null)
    }
}
'''
        self.check(source, fixture=fixture, expected='null\n')
        self.check(source.replace('parser.lastMatch', 'TokenMatch()'), (5, 9, 29, 17, 23), fixture=fixture)
        self.check(source.replace('expect(parser.lastMatch).toBe(null)', 'let id = parser.lastMatch.id'),
                   (5, 18, 37, 20, 25),
                   fixture=fixture, code='binding.unresolved-member')

    def test_throw_guard_continuation(self):
        source = '''package app
class Main {
    public static main() { Main().run() }
    public run() {
        let marker = Failure("controlled-remove")
        check(marker, marker)
        try { check(null, marker) }
        catch (Object caught) { external js { console.log(#{caught} === #{marker}); } }
    }
    public check(Failure? input, Failure marker) {
        let cleanupError = input
        if (!cleanupError) { throw marker }
        expect(cleanupError.message).toBe("controlled-remove")
    }
}
'''
        fixture = {'Failure': 'package app\nclass Failure { public construct(visible String? message) {} }\n', 'Test': TEST}
        self.check(source, fixture=fixture, expected='controlled-remove\ntrue\n')
        for guard, first in (('', 74), ('if (cleanupError) { throw marker }', 82),
                             ('if (!cleanupError) { if (input) { throw marker } }', 89)):
            self.check(source.replace('if (!cleanupError) { throw marker }', guard),
                       (13, 9, 37, first, first + 6), fixture=fixture)

    def test_consecutive_diagnostic_guards(self):
        source = '''package app
class Main {
    public static main() { Main().run() }
    public run() {
        let a = Failure.lookup("first")
        let b = Failure.lookup("second")
        if (!a) throw Failure("missing")
        if (!b) throw Failure("missing")
        if (a.code == "private") return
        expect(a.code).toBe("first")
        expect(b.code).toBe("second")
    }
}
'''
        fixture = {'Failure':'''package app
class Failure {
    public construct(visible String code) {}
    public static lookup(String message) -> Failure? => null { return Failure(message) }
}
''','Test': TEST}
        self.check(source, fixture=fixture, expected='first\nsecond\n')
        self.check(source.replace('let a =', 'var Failure? a ='), (10, 9, 23, 73, 79), fixture=fixture)

    def test_inferred_text_nullable_lookup(self):
        primitive = Path(__file__).resolve().parents[2] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
        binder = (primitive / 'PrimitiveExpressionBinder.flat').read_text()
        start = binder.index('        var UserClassSemanticType? inferredText')
        snippet = binder[start:binder.index('                widenArrayPrefix(', start)]
        source = '''package app
class PrimitiveCallSyntax {}
class SemanticType {
    public value() -> Int { return 1 }
    public kind() -> String { return "string" }
}
class UserClassSemanticType extends SemanticType { public construct(Int id) {} }
class Choices { visible Int count = 1; visible Int first = 0 }
class Context { public candidates(String name) -> Choices { return Choices() } }
class Bound { visible SemanticType semanticType = SemanticType() }
class Items {
    visible Items iterator => this
    var Bool done = false
    visible Bool hasNext => !done
    visible PrimitiveCallSyntax stepNext => take()
    public take() -> PrimitiveCallSyntax { done = true; return PrimitiveCallSyntax() }
}
class Main {
    public static main() { Main().run(null, false, Items()); Main().run(Context(), false, Items()) }
    bindElement(PrimitiveCallSyntax element, SemanticType? expected) -> Bound { return Bound() }
    run(Context? context, Bool contextualElement, Items literalElements, SemanticType? fallbackElement = null) {
        var SemanticType elementType
''' + snippet + '''            }
        }
        external js { console.log("ok"); }
    }
}
'''
        self.check(source, fixture={'Test': TEST}, expected='ok\nok\n')

    def test_nested_implicit_async_call(self):
        source = '''package app
class Main {
    public static async main() { Main().run() }
    async runSelectedAirship(String executable, String compiler, File root, String[] command) -> Int { return 0 }
    async run() {
        let root = File("root")
        let executable = root.normalizedLocation
        let compiler = root.normalizedLocation
        expect(runSelectedAirship(executable, compiler, root, ["install", "main"])).toBe(0)
    }
}
'''
        array = CLI.parents[2] / 'test-fixtures/field-array-literal/Array.flat'
        fixture = {'Test': TEST, 'Array': array.read_text(),
                   'File': 'package app\nclass File { public construct(visible String normalizedLocation) {} }',
                   'String': 'package flat\nclass String { public construct(visible native String text) {} }'}
        self.check(source, fixture=fixture, expected='0\n')
        self.check(source.replace('"main"', '42'), (9, 9, 80, 67, 84), fixture=fixture)
        self.check(source.replace(', root,', ', 42,'), (9, 9, 82, 67, 84), fixture=fixture)

    def test_qualified_lookup_segments(self):
        source = '''package app
class Main {
    public static main() { Main().run() }
    public run() {
        let root = Root()
        let context = Context()
        expect(root.lookup(["library", "Example", "value"], context).found).toBe(true)
    }
}
'''
        fixture = {'Root': '''package app
class Root {
    visible Bool found = true
    public lookup(String[] segments, Context context) -> Root { return this }
}
''', 'Context':'package app\nclass Context {}',
                   'Test': TEST, 'String': 'package flat\nclass String { public construct(visible native String text) {} }'}
        self.check(source, fixture=fixture, expected='true\n')
        for invalid, end in [('null', 71), ('1', 68), ('false', 72)]:
            self.check(source.replace('"Example"', invalid), (7, 9, end, 36, 55), fixture=fixture)

    def test_default_getters(self):
        self.check()

    def test_wrapped_property(self):
        for operand, result, end, last in (
                ('!matcher.partial', 'true', 33, 43),
                ('matcher.partial ? false : true', 'true', 47, 46),
                ('true ? matcher.partial : true', 'false', 46, 46),
                ('false ? true : matcher.partial', 'false', 47, 46),
                ('pass(matcher.partial)', 'false', 38, 45)):
            with self.subTest(operand=operand):
                source = MAIN.replace('matcher.partial).toBe(false)', f'{operand}).toBe({result})').replace(
                    '    }\n}', '    }\n    public pass(Bool flag) => flag\n}')
                self.check(source, expected=f'{result}\ntrue\n')
                self.check(source.replace('partial', 'unknown'), (7, 9, end, 36, last))

    def test_comparison_operands(self):
        source = MAIN.replace('matcher.partial', 'Keys.key(1) == Keys.key(2)').replace(
            'ordinary.emitted', 'matcher.partial != ordinary.emitted')
        fixture = {'Test': TEST, 'Matcher': MATCHER, 'Result': RESULT,
                   'Keys': 'package app\nclass Keys { public static key(Int value) -> Int => value }'}
        self.check(source, fixture=fixture)

    def test_inherited_member_call(self):
        source = MAIN.replace('matcher.partial', 'matcher.generateNodes()')
        self.check(source)
        self.check(source.replace('generateNodes()', 'generateNodes(1)'), (7, 9, 41, 36, 45))
        self.check(source.replace('generateNodes()', 'missing()'), (7, 9, 34, 36, 44))
        self.check(source.replace('false', '1'), (7, 9, 40, 36, 44))

    def test_invalid_inputs(self):
        for old, new, span in [
                ('partial', 'unknown', (7, 9, 32, 36, 42)),
                ('ordinary.emitted', 'missing.emitted', (8, 9, 32, 47, 53)),
                ('false', '1', (7, 9, 32, 36, 42)),
                ('true', 'null', (8, 9, 33, 47, 53)),
                ('matcher.partial', 'matcher.partial, true', (7, 9, 38, 36, 44)),
                ('ordinary.emitted', 'ordinary.emitted, false', (8, 9, 40, 47, 55))]:
            with self.subTest(replacement=new):
                self.check(MAIN.replace(old, new), span)

    def test_applied_array_argument(self):
        source = '''package app
class Main {
    public static main() { Main().run() }
    public run() {
        let producer = Producer()
        expect(producer.items()).toBe([Left(), Right()])
    }
}
'''
        fixture = {
            'Item': 'package app\nclass Item {}',
            'Left': 'package app\nclass Left extends Item { public construct() { external js { console.log(1); } } }',
            'Right': 'package app\nclass Right extends Item { public construct() { external js { console.log(2); } } }',
            'Other': 'package app\nclass Other {}',
            'Producer': 'package app\nclass Producer { public items() -> Item[] => [Item()] }',
            'Test': '''package library
class Test<X> {
    public construct(visible X data) {}
    public toBe(X other, String? message = null) => true {
        external js { console.log(#{other}.length); }
    }
    public static expect<T>(T obj) => Test<T>(obj)
    public static expect(func()) => Test<func()>(func)
}
'''}
        self.check(source, fixture=fixture, expected='1\n2\n2\n')
        for invalid, end, last in [('Other()', 55, 49), ('null', 52, 47), ('1', 49, 47), ('false', 53, 47)]:
            with self.subTest(element=invalid):
                self.check(source.replace('Right()', invalid), (6, 48, end, 46, last), fixture=fixture,
                           code='type.array-element-conversion')

    def test_nested_member_array_argument(self):
        source = '''package app
class Main {
    public static main() { run(Entry()) }
    public static run(Entry? input) {
        let constructor = input
        if (!constructor) { throw Missing() }
        expect(constructor.callStatic(TestClass.class, ["test", "bob"])).toBe(TestClass("test", "bob"))
    }
}
'''
        fixture = {
            'Object': 'package flat\nclass Object {}',
            'String': 'package flat\nclass String extends Object { public construct(visible native String text) {} }',
            'Class': 'package app\nclass Class {}',
            'Missing': 'package app\nclass Missing {}',
            'TestClass': '''package app
import flat/Object
import flat/String
class TestClass extends Object {
    public construct(String first, String last) {
        let a = first.text
        let b = last.text
        external js { console.log(#{a}, #{b}); }
    }
}
''',
            'Entry': '''package app
import flat/Object
import flat/String
class Entry {
    public callStatic(Class c, Object[] args) -> Object {
        return TestClass((String)args[0], (String)args[1])
    }
}
''',
            'Test': TEST.replace("if (#{actual} !== #{other}) throw Error('failed'); console.log(#{actual});",
                                 "console.log(#{actual}.constructor === #{other}.constructor);")}
        self.check(source, fixture=fixture, expected='test bob\ntest bob\ntrue\n')
        invalid = source.replace('"bob"]', 'null]')
        self.check(invalid, (7, 9, 72, 42, 59), fixture=fixture)
        self.check(source.replace('        if (!constructor) { throw Missing() }\n', ''),
                   (6, 9, 73, 31, 48), fixture=fixture)
        self.check(source.replace('TestClass.class, ', ''), (7, 9, 56, 42, 55), fixture=fixture)
        # Rival signatures must not lend their element type to the literal.
        rival = fixture['Entry'].replace('class Entry {', '''class Entry {
    public callStatic(Class c, Int[] args) -> Object => TestClass("a", "b")''')
        self.check(source, (7, 9, 73, 42, 59), fixture={**fixture, 'Entry': rival})
        # Outside the overloaded assertion the element diagnostic is directly visible.
        direct = invalid.replace('expect(constructor', 'let actual = constructor').replace(
            ')).toBe(', ')\n        expect(actual).toBe(')
        self.check(direct, (7, 71, 75, 56, 57), fixture=fixture, code='type.array-element-conversion')
