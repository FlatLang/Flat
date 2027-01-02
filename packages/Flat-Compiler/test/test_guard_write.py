"""A guarded receiver stays present across member writes."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ITEM = '''package probe
class Item {
    visible var Bool enabled = false
    var Bool hidden = false
    public touch() {}
}
'''
MAIN = '''package probe
class Main {
    public static run(Item? input) -> Bool {
        if (let arg = input) {
            arg.touch()
            arg.enabled = true
            return arg.enabled
        }
        return false
    }
    public static main() {
        let item = Item()
        let a = run(item)
        let b = run(null)
        let changed = item.enabled
        external js { console.log(#{a}, #{b}, #{changed}); }
    }
}
'''


class GuardWrite(unittest.TestCase):
    def check(self, main=MAIN, error=None, support=ITEM, expected='true false true\n', extra=(), thrown=None, error_file='Main.flat'):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Item.flat'
            src.write_text(main)
            ext.write_text(support)
            files = [src, ext]
            for name, contents in extra:
                path = Path(tmp, name)
                path.write_text(contents)
                files.append(path)
            for i, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        if thrown is not None:
                            run = subprocess.run(['node', out], text=True, capture_output=True, timeout=10)
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn(thrown, run.stderr)
                            self.assertEqual(run.stdout, '')
                            continue
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         expected)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'] and report['cleanupSettled'], report)
                    self.assertEqual(report['diagnosticCount'], 1, report)
                    self.assertFalse(Path(str(out) + '.flat-incremental.json.lock').exists())
                    record, = report['records']
                    self.assertEqual(record['code'], error[0])
                    self.assertIn(error[1], record['message'])
                    self.assertEqual(Path(record['source']).resolve(), (src.parent / error_file).resolve())
                    span = record['range']
                    if len(error) == 4:
                        self.assertEqual((span['startTokenIndex'], span['endTokenIndex']), error[3])
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error[2])

    def test_cascade_effects(self):
        item = '''package probe
class Item {
    public async work(Int n, Int offset = 0) -> Int {
        external js { console.log('begin', #{n}); await Promise.resolve(); console.log('done'); }
        return n
    }
    public save(Int n) { external js { console.log('save', #{n}); } }
    public async fail() { throw this }
}
'''
        main = '''package probe
class Main {
    public static make() -> Item {
        let item = Item()
        external js { console.log('make'); globalThis.original = #{item}; }
        return item
    }
    public static async value() -> Int {
        external js { await Promise.resolve(); console.log('value'); }
        return 7
    }
    public static async main() {
        let result = CALL
        external js { console.log('after', typeof #{result}.then); console.log((await #{result}) === globalThis.original); }
    }
}
'''
        for call, trace in [
            ('make():work(1)', 'make\nbegin 1\ndone\nafter undefined\ntrue\n'),
            ('make():work(n: 1)', 'make\nbegin 1\ndone\nafter undefined\ntrue\n'),
            ('make():save(value())', 'make\nvalue\nsave 7\nafter undefined\ntrue\n'),
            ('make():work(2)$', 'make\nbegin 2\nafter function\ndone\ntrue\n'),
        ]:
            with self.subTest(call=call):
                self.check(main.replace('CALL', call), support=item, expected=trace)
        rejection = main.split('        let result')[0] + '''
        try { let never = make():fail() }
        catch (Object caught) { external js { console.log('caught', #{caught} === globalThis.original); } }
    }
}
'''
        self.check(rejection, support=item, expected='make\ncaught true\n')

        sync = main.split('        let result')[0].replace('async main()', 'main()') + '''
        let result = make():work(1)
    }
}
'''
        self.check(sync, ('semantic.invalid-await', 'async function', (14, 22, 14, 36)), support=item)

    def test_snapshot(self):
        self.check()

    def test_invalid_targets(self):
        for target, code in [('input.enabled', 'binding.unresolved-member'),
                             ('arg.hidden', 'binding.inaccessible-field'),
                             ('arg.missing', 'binding.unresolved-member')]:
            self.check(MAIN.replace('arg.enabled =', target + ' ='),
                       (code, target.split('.')[1], (6, 13, 6, 13 + len(target))))

    def test_lexical_match_labels(self):
        source = '''package probe
class Main {
    static Int PACKAGE_EXPECT_NAME = 1
    static Int COMPONENT = 2
    static Int FINISHED = 3
    public static read(Int n) -> Int { external { console.log(#{n}); } return n }
    public accept(Int state, Int COMPONENT) -> Int {
        match read(state) {
            PACKAGE_EXPECT_NAME => COMPONENT => return 7
            FINISHED => return 9
        }
        return 0
    }
    public static main() {
        let scanner = Main()
        let a = scanner.accept(1, 4)
        let b = scanner.accept(2, 4)
        let c = scanner.accept(3, 4)
        let d = scanner.accept(4, 4)
        external js { console.log(#{a}, #{b}, #{c}, #{d}); }
    }
}
'''
        item = 'package probe\nclass Item { private static Int SECRET = 2 }\n'
        expected = '1\n2\n3\n4\n7 0 9 7\n'
        self.check(source, support=item, expected=expected)
        self.check(source.replace('Int FINISHED', 'Long FINISHED'), support=item, expected=expected)
        local = source.replace('public accept(Int state, Int COMPONENT) -> Int {',
                               'public static accept(Int state, Int input) -> Int {\n        let COMPONENT = input')
        self.check(local.replace('scanner.accept', 'Main.accept'), support=item, expected=expected)
        self.check(source.replace('PACKAGE_EXPECT_NAME =>', 'Item.SECRET =>'),
                   ('binding.inaccessible-field', 'not visible', (9, 13, 9, 24), (55, 58)), support=item)
        self.check(source.replace('COMPONENT =>', 'SECRET =>'),
                   ('binding.unresolved-reference', 'SECRET', (9, 36, 9, 42), (57, 58)), support=item)
        self.check(source.replace('Int FINISHED = 3', 'Bool FINISHED = true'),
                   ('type.primitive-conversion', 'cannot convert', (10, 13, 10, 21), (61, 62)), support=item)

    def test_parameter_specialization(self):
        binder = (Path(__file__).resolve().parents[2] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
                  / 'PrimitiveClassBinder.flat').read_text()
        start = binder.index('requireNullableDefault(value, type)')
        specialization = binder[binder.index('\n', start):binder.index('var BoundExpression defaultValue', start)].strip()
        model = '''package probe
class Method {}
class SemanticType { public construct(visible Int value) {} }
class PrimitiveStructuralTypeResolver {
    public construct(visible Int interfaces) {}
    public specializedParameterType(Method method, Int index, SemanticType type) -> SemanticType {
        return SemanticType(type.value + index)
    }
}
'''
        main = '''package probe
class Main {
    public read(Method? method = null) -> SemanticType {
        let interfaces = 0
        let index = 2
        var SemanticType type = method ? SemanticType(40) : SemanticType(1)
        BODY
        return type
    }
    public static main() {
        let owner = Main()
        let a = owner.read(Method()).value
        let b = owner.read().value
        external js { console.log(#{a}, #{b}); }
    }
}
'''
        self.check(main.replace('BODY', specialization), support=model, expected='42 1\n')
        call = 'PrimitiveStructuralTypeResolver(interfaces: interfaces).specializedParameterType(method, index, type)'
        self.check(main.replace('BODY', 'type = ' + call),
                   ('type.call-no-match', 'specializedParameterType', (7, 16, 7, 71), (42, 48)), support=model)

    def test_constructor_setup_nullable_initializer(self):
        setup = (Path(__file__).resolve().parents[2] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
                 / 'PrimitiveConstructorSetup.flat').read_text()
        start = setup.index('let local = (BoundLocalDeclarationStatement)statement')
        visit = setup[setup.index('\n', start) + 1:setup.index('                // A synthesized', start)]
        model = '''package probe
class BoundExpression {}
class BoundLocalDeclarationStatement { public construct(visible BoundExpression? initializer) {} }
'''
        main = '''package probe
class Main {
    public lowerExpression(BoundExpression expression) -> BoundExpression {
        external { console.log('visit'); }
        return expression
    }
    public validate(BoundLocalDeclarationStatement local) {
BLOCK    }
    public static main() {
        let check = Main()
        check.validate(BoundLocalDeclarationStatement(null))
        check.validate(BoundLocalDeclarationStatement(BoundExpression()))
    }
}
'''
        self.check(main.replace('BLOCK', '                lowerExpression(local.initializer)\n'),
                   ('type.call-no-match', "No overload of 'lowerExpression'", (8, 17, 8, 51), (28, 34)),
                   support=model)
        self.check(main.replace('BLOCK', visit), support=model, expected='visit\n')

    def test_nullable_text_equality(self):
        text = """package flat
class String {
    visible native String data
    public construct(native String value) { data = value }
    public equals(String other) -> Bool {
        var Bool same = false
        external { #{same} = #{data} === #{other.data}; }
        return same
    }
    public equals(String? other) -> Bool => false
}
"""
        main = """package probe
class Main {
    public static read(String? input) -> String? {
        external { console.log('read'); }
        return input
    }
    public static mark() -> Int {
        external { console.log('mark'); }
        return 7
    }
    public static compare(String? input) {
        let a = input == "7"
        let b = "7" != input
        let c = read(input) != "#{mark()}"
        let d = "#{mark()}" == read(input)
        external { console.log(#{a}, #{b}, #{c}, #{d}); }
    }
    public static main() {
        compare(null)
        compare("7")
        compare("other")
    }
}
"""
        trace = 'read\nmark\nmark\nread\n'
        miss = trace + 'false true true false\n'
        self.check(main, support=text, expected=miss + trace + 'true false false true\n' + miss)

        invalid = """package probe
class Main {
    public static check(String? input, native String raw) -> Bool {
        if (EXPR) return true
        return false
    }
    public static main() {}
}
"""
        for expr in ['input == raw', 'raw != input', 'input == "7"', '"7" != input']:
            library = text if 'raw' in expr else text.replace('package flat', 'package probe')
            self.check(invalid.replace('EXPR', expr), ('type.binary', 'nullable:class:', (4, 13, 4, 25), (22, 25)),
                       support=library)

    def test_external_static_pair(self):
        main = '''package probe
class Main {
    public static main() {
        let pair = Pair<Int,Int?>(0, null)
        HashMap<Int,Int?>().toJsObject(pair)
    }
}'''
        owner = '''package probe
class HashMap<K,V> {
    static toJsonValue(Object obj) -> Object { external { console.log('convert'); } return obj }
    public toJsObject(Pair<K,V> _x) {
        external { console.log(#{toJsonValue(_x.key)}, #{toJsonValue(_x.value)}); }
    }
}'''
        files = [('Object.flat', 'package flat\nclass Object {}'),
                 ('Pair.flat', 'package probe\nclass Pair<Key, Value> { public construct(public Key key, public Value value) {} }'),
                 ('Other.flat', 'package probe\nclass Other { public toJsonValue() -> Int => 9 }')]
        self.check(main, support=owner, extra=files, expected='convert\nconvert\n0 null\n')
        instance = owner.replace('static toJsonValue', 'public toJsonValue')
        self.check(main, support=instance, extra=files, expected='convert\nconvert\n0 null\n')
        for source, span, tokens in [
            (instance.replace('Pair<K,V>', 'Pair<K,V?>'), (5, 58, 5, 79), (41, 42)),
            (instance.replace('Object obj', 'Bool obj').replace('return obj', 'return Object()'),
             (5, 34, 5, 53), (42, 43)),
        ]:
            self.check(main, ('type.call-no-match', "No overload of 'toJsonValue'", span, tokens),
                       support=source, extra=files, error_file='Item.flat')

    def test_extension_array_literal(self):
        main = r'''package probe
import lib/Scan
import flat/datastruct/list/Array
class Main { visible Int count = 2
    public static main() {
        let contents = "abc"
        var Int index = 2
        let lastPathValue = Main()
        let startIndex = contents.nextIndexThatDoesntContain([' ', '\t', '\n', '\r', ':'], index + lastPathValue.count + 3)
        external { console.log(#{startIndex}); }
    }
}'''
        array = '''package flat/datastruct/list
class Array<E> { public construct(visible native_array E[] data, visible Int count) {
    external { console.log('allocate', JSON.stringify(#{data})); }
} }'''
        scan = '''package lib
import flat/datastruct/list/Array
extension class Scan {
    public nextIndexThatDoesntContain(String this, Char[] searchChars, Int start = 0, Int direction = 1, Int defaultReturnValue = -1) -> Int {
        return searchChars.count + start + direction + defaultReturnValue
    }
}'''
        files = [('Array.flat', array)]
        literal = r"[' ', '\t', '\n', '\r', ':']"
        expected = r'allocate [" ","\t","\n","\r",":"]' + '\n12\n'
        self.check(main, support=scan, extra=files, expected=expected)
        typed = main.replace(literal, 'chars').replace('let startIndex', f'let Char[] chars = {literal}; let startIndex')
        self.check(typed, support=scan, extra=files, expected=expected)
        effects = main.replace('contents.next', 'read().next').replace(literal, '[mark(), mark()]').replace(
            'index + lastPathValue.count + 3', 'offset()').replace('    public static main', '''    public static read() -> String { external { console.log('receiver'); } return "abc" }
    public static mark() -> Char { external { console.log('element'); } return ':' }
    public static offset() -> Int { external { console.log('index'); } return 7 }
    public static main''')
        self.check(effects, support=scan, extra=files,
                   expected='receiver\nelement\nelement\nallocate [":",":"]\nindex\n9\n')
        native = scan.replace('extension class Scan {', '''extension class Scan {
    public nextIndexThatDoesntContain(String this, native_array Char[] chars, Int start) -> Int => 99''')
        self.check(main, support=native, extra=files, expected='99\n')
        shorter = '    public nextIndexThatDoesntContain(String this, Char[] chars, Int start) -> Int => 88'
        for overloads in [scan.replace('extension class Scan {', 'extension class Scan {\n' + shorter),
                          scan[:-1] + shorter + '\n}']:
            self.check(main, support=overloads, extra=files, expected=expected.splitlines()[0] + '\n88\n')
        tied = shorter.replace('Int start)', 'Int start, Bool flag = true, Int other = 3)')
        self.check(main, ('type.call-ambiguous', "Call to 'nextIndexThatDoesntContain' is ambiguous",
                          (9, 26, 9, 34), (46, 47)), support=scan[:-1] + tied + '\n}', extra=files)
        lazy = scan.replace('Char[] searchChars', 'lazy Char[] searchChars').replace('searchChars.count + ', '')
        self.check(effects, support=lazy, extra=files, expected='receiver\nindex\n7\n')
        asynchronous = scan.replace('public next', 'public async next')
        promise = main.replace('static main', 'static async main').replace('+ 3)', '+ 3)$').replace(
            'console.log(#{startIndex})', 'console.log(#{startIndex} instanceof Promise)')
        self.check(promise, support=asynchronous, extra=files, expected=expected.splitlines()[0] + '\ntrue\n')
        self.check(promise.replace(literal, 'chars').replace('let startIndex', f'let Char[] chars = {literal}; let startIndex'),
                   support=asynchronous, extra=files, expected=expected.splitlines()[0] + '\ntrue\n')
        self.check(promise.replace('+ 3)$', '+ 3)'), support=asynchronous, extra=files,
                   expected=expected.splitlines()[0] + '\nfalse\n')
        other = scan.replace('flat/datastruct/list', 'other').replace('Char[]', 'Array<Char>')
        for source, library, extra, span, tokens in [
            (main.replace(literal, '[1]'), scan, files, (9, 26, 9, 34), (46, 47)),
            (main.replace('index + lastPathValue.count + 3', 'true'), scan, files, (9, 26, 9, 34), (46, 47)),
            (typed.replace('let Char[]', 'let native_array Char[]'), scan, files, (9, 88, 9, 96), (65, 66)),
            (main, other, files + [('Other.flat', array.replace('flat/datastruct/list', 'other'))],
             (9, 26, 9, 34), (46, 47)),
        ]:
            self.check(source, ('type.call-no-match', "No overload of 'nextIndexThatDoesntContain'", span, tokens),
                       support=library, extra=extra)

    def test_named_extension_direction(self):
        main = """package probe
import lib/Scan
class Main {
    public static mark(Int n) -> Int {
        external { console.log(#{n}); }
        return n
    }
    public static main() {
        let a = Item(mark(10)).scan(mark(4) - 1, direction: -1)
        let b = Item(mark(20)).scan(direction: mark(-1), start: mark(5))
        let c = Item(30).scan(direction: -1)
        let d = Item(40).scan(2)
        external { console.log(#{a}, #{b}, #{c}, #{d}); }
    }
}
"""
        item = 'package probe\nclass Item { public construct(visible Int offset) {} }\n'
        scan = """package lib
import probe/Item
extension class Scan {
    public scan(Item this, Int start = 0, Int direction = 1, Int fallback = -1) -> Int {
        return this.offset + start + direction + fallback
    }
    public scan(Item this, Bool start, Bool direction) -> Int => 99
}
"""
        self.check(main, support=item, extra=[('Scan.flat', scan)], expected='10\n4\n20\n-1\n5\n11 23 28 42\n')

        member = item.replace('class Item {', 'class Item { public scan(Int start, Int direction) -> Int { return 88 } ')
        self.check(main, support=member, extra=[('Scan.flat', scan)], expected='10\n4\n20\n-1\n5\n88 88 28 42\n')
        shorter = scan.replace('Bool start, Bool direction', 'Int start, Int direction')
        self.check(main, support=item, extra=[('Scan.flat', shorter)], expected='10\n4\n20\n-1\n5\n99 99 28 42\n')
        for source, library, span, tokens in [
            (main.replace('direction: -1', 'direction: true', 1), scan, (9, 17, 9, 66), (35, 56)),
            (main.replace('direction: -1', 'side: -1', 1), scan, (9, 17, 9, 59), (35, 57)),
            (main, scan.replace('public scan(Item this, Int', 'scan(Item this, Int'), (9, 37, 9, 48), (45, 51)),
            (main.replace('import lib/Scan', ''), scan, (9, 17, 9, 64), (31, 53)),
        ]:
            self.check(source, ('type.call-no-match', "No overload of 'scan'", span, tokens),
                       support=item, extra=[('Scan.flat', library)])

    def test_named_receiver_mapper(self):
        main = """package probe
import static probe/Item
class Main {
    public construct(visible Int bias) {}
    adjust(Int value) -> Int => value + bias
    mapper(Int value) => adjust(value)
    public async run() -> Int {
        return question(value: 3, responseMatcher: n => n > 0, responseMapper: mapper)
    }
    public static async main() {
        let a = Main(4).run()
        let b = Main(5).run()
        external { console.log(#{a}, #{b}); }
    }
}
"""
        item = """package probe
class Item {
    public static async question(Int value, responseMatcher(Int n) -> Bool, responseMapper(Int n) -> Int) -> Int {
        if (responseMatcher(value)) return responseMapper(value)
        return 0
    }
}
"""
        self.check(main, support=item, expected='7 8\n')

        definition = 'mapper(Int value) => adjust(value)'
        dynamic = main.replace(definition, 'public mapper(Int value) -> Int => adjust(value)').replace(
            'let b = Main(5).run()', 'let Main child = Child()\n        let b = child.run()')
        self.check(dynamic + 'class Child extends Main { public construct() { super(5) } '
                   'override public mapper(Int value) -> Int => 42\n}\n', support=item, expected='7 42\n')
        shadow = main.replace('run()', 'run(mapper(Int x) -> Int)', 1).replace('.run()', '.run(n => n + 10)')
        self.check(shadow, support=item, expected='13 13\n')
        inherited = main.replace('class Main {', 'class Base { mapper(Int value) -> Int => value\n}\n'
                                 'class Main extends Base {').replace(definition, '')
        self.check(inherited.replace('Base { mapper', 'Base { public mapper'), support=item, expected='3 3\n')
        overload = item[:-2] + item[item.index('    public'):].replace(
            'responseMapper(Int n)', 'responseMapper(Bool n)').replace('responseMapper(value)', 'responseMapper(true)')
        self.check(main, support=overload, expected='7 8\n')
        for invalid, span, tokens in [
            (inherited, (10, 16, 10, 87), (54, 72)),
            (main.replace(definition, 'mapper(Int value) -> Bool => true'), (8, 16, 8, 87), (48, 66)),
            (main.replace(definition, 'async mapper(Int value) -> Int => value'), (8, 16, 8, 87), (49, 67)),
            (main.replace(definition, definition + '\n    mapper(Int other) -> Int => other'), (9, 16, 9, 87), (58, 76)),
            (main.replace('return question', 'let mapper = 0\n        return question'), (9, 80, 9, 86), (69, 70)),
            (main.replace('    adjust(', '    visible Int mapper = 0\n    adjust('), (9, 80, 9, 86), (70, 71)),
        ]:
            self.check(invalid, ('type.call-no-match', "No overload of 'question'", span, tokens), support=item)
        static = main.replace('public async run()', 'public static async run()').replace(
            'Main(4).run()', 'run()').replace('Main(5).run()', 'run()')
        self.check(static, ('binding.unresolved-reference', "Unknown local 'mapper'", (8, 80, 8, 86), (66, 67)),
                   support=item)

    def test_prompt_result_receiver(self):
        # Retain the published contract; replace terminal I/O with a deterministic answer.
        path = CLI.parents[3] / 'Read-Line/src/flat/readline/ReadLine.flat'
        header = 'public static async question(' + path.read_text().split(
            'public static async question(', 1)[1].split('\n        native_array', 1)[0]
        item = """package probe
class Item {
    public trim() -> Int => 7
    HEADER
        return responseMapper(value)
    }
}
""".replace('HEADER', header.replace('String', 'Item'))
        main = """package probe
import static probe/Item
class Main {
    public static async main() {
        let answer = question(Item()).trim()
        external { console.log(#{answer}); }
    }
}
"""
        self.check(main, support=item, expected='7\n')
        for result in ('Item?', 'Item => null'):
            self.check(main, ('type.call-no-match', "No overload of 'trim'", (5, 22, 5, 38), (20, 26)),
                       support=item.replace(') -> Item {', ') -> ' + result + ' {'))

    def test_class_callback_interpolation(self):
        source = '''package probe
class Main {
    public static main() {
        let result = Item().run()
        external { console.log(#{result}); }
    }
}
'''
        item = '''package probe
class Item {
    visible Int prefix = 3
    public run() -> String => this.map({ "#{this.prefix}/#_:#_" })
    public map<Out>(fn(Int x, Int i) -> Out) -> Out { return fn(7, 8) }
}
'''
        self.check(source, support=item, expected='3/7:8\n')
        for inputs, end in [('#_:#_:#_', 70), ('#_:#missing', 73)]:
            self.check(source, ('type.call-no-match', "No overload of 'map'", (4, 31, 4, end), (17, 25)),
                       support=item.replace('#_:#_', inputs), error_file='Item.flat')

    def test_hashmap_stream_receiver(self):
        # Bind the consumer before the map body, as in CleanService.
        path = CLI.parents[3] / 'Datastruct/src/flat/datastruct/HashMap.flat'
        override = next(line for line in path.read_text().splitlines() if 'override public toArray(' in line)
        source = '''package probe
import flat/datastruct
import flat/stream/StreamListExtensions
class Main {
    public static main() {
        let map = HashMap<Int, Bool>(Pair<Int, Bool>(7, true))
        let result = map.toArray().stream().key
        external { console.log(#{result}); }
    }
}
'''
        table = '''package flat/datastruct
import flat/datastruct/list/List
import flat/datastruct/list/Array
class HashMap<K,V> implements List<Pair<K,V>> {
    override public firstValue() -> Pair<K,V> => entry
    public construct(visible Pair<K,V> entry) {}
    public map<Out>(func(Pair<K,V> x) -> Out) -> Out[] { return [func(entry)] }
OVERRIDE
}
'''.replace('OVERRIDE', override)
        extra = [('ZHashMap.flat', table),
                 ('Array.flat', '''package flat/datastruct/list
class Array<E> implements List<E> { public construct(visible native_array E[] data, Int n) {} override public firstValue() -> E => data[0]
override public toArray() -> E[] => this }
'''),
                 ('List.flat', '''package flat/datastruct/list
interface List<E> { public firstValue() -> E
public toArray() -> E[] }
'''),
                 ('StreamListExtensions.flat', '''package flat/stream
import flat/datastruct/list/List
extension class StreamListExtensions { public stream<Out>(List<Out> this) -> Out => this.firstValue() }
'''),
        ]
        pair = 'package flat/datastruct\nclass Pair<K,V> { public construct(visible K key, visible V value) {} }\n'
        self.check(source, support=pair, extra=extra, expected='7\n')
        self.check(source.replace('let result', 'let Bool result'),
                   ('binding.local-initializer-type', 'primitive:Int -> primitive:Bool', (7, 9, 7, 53), (43, 58)),
                   support=pair, extra=extra)

    def test_implicit_async_array_overload(self):
        source = '''package probe
class Main {
    public static async main() { Item().create(String()) }
}
'''
        item = '''package probe
import flat/datastruct/list/Array
class Item {
    public async create(String target) => create([target])
    public async create(String[] targets) {
        let n = targets.count
        external { console.log(#{n}); }
    }
}
'''
        extra = [('String.flat', 'package flat\nclass String {}\n'),
                 ('Array.flat', 'package flat/datastruct/list\nclass Array<E> { public construct(native_array E[] data, visible Int count) {} }\n')]
        self.check(source, support=item, extra=extra, expected='1\n')
        for operand in ('false', '12345'):
            self.check(source, ('type.call-no-match', "No overload of 'create'", (4, 43, 4, 58), (21, 27)),
                       support=item.replace('[target]', f'[{operand}]'), extra=extra, error_file='Item.flat')

    def test_implicit_array_boundaries(self):
        main = '''package probe
class Main { public static async main() { Item().create(String()) } }
'''
        item = '''package probe
import flat/datastruct/list/Array
class Item {
    public async create(String target) => create([target])
    public async create(String[] targets) {
        external { console.log(42); }
    }
}
'''
        array = 'class Array<E> { public construct(native_array E[] data, visible Int count) {} }\n'
        extra = [('String.flat', 'package flat\nclass String {}\n'),
                 ('Array.flat', 'package flat/datastruct/list\n' + array)]
        self.check(main, support=item.replace('targets)', 'targets, Int flag = 2)'), extra=extra, expected='42\n')
        self.check(main, ('type.primitive-conversion', 'cannot convert', (4, 60, 4, 68), (27, 30)),
                   support=item.replace('[target]', '[target], [target]').replace('targets)', 'targets, String other)'),
                   extra=extra, error_file='Item.flat')
        lookalike = item.replace('flat/datastruct/list', 'unrelated').replace('String[]', 'Array<String>')
        for support, files, end, tokens in [
            (lookalike, extra + [('Other.flat', 'package unrelated\n' + array)], 59, (17, 23)),
            (item.replace('targets)', 'targets, Int required)'), extra, 59, (21, 27)),
            (item.replace('[target]', 'target, [target]'), extra, 67, (21, 29)),
        ]:
            with self.subTest(tokens=tokens):
                self.check(main, ('type.call-no-match', "No overload of 'create'", (4, 43, 4, end), tokens),
                           support=support, extra=files, error_file='Item.flat')

    def test_data_storage_overload(self):
        source = '''package probe
class Main {
    public static main() {
        let a = Item(true).value
        let b = Item(value: 8).value
        let c = Item().value
        external { console.log(#{a}, #{b}, #{c}); }
    }
}
'''
        item = '''package probe
data class Item {
    visible Int value
    visible Int cached = mark()
    private Int hidden
    data_ignore Int ignored
    public static mark() -> Int { external { console.log('field'); } return 1 }
    public construct(Bool flag) { this(value: 7); external { console.log('explicit'); } }
}
'''
        self.check(source, support=item, expected='field\nexplicit\nfield\nfield\n7 8 0\n')
        self.check(source.replace('Item(value: 8).value', 'Item(cached: 8).cached'),
                   support=item, expected='field\nexplicit\nfield\n7 8 0\n')
        for name, end in [('hidden', 32), ('ignored', 33), ('absent', 32)]:
            self.check(source.replace('value: 8', f'{name}: 8'),
                       ('type.call-no-match', "No overload of 'Item'", (5, 17, 5, end), (23, 29)), support=item)

    def test_throw_before_linear_delegation(self):
        source = '''package probe
class Main {
    public static main() {
        let a = Item(true).value
        external { console.log(#{a}); }
    }
}
'''
        item = '''package probe
class Item {
    visible Int marker = mark(4)
    public construct(visible Int value) { external { console.log('body'); } }
    public static mark(Int n) -> Int { external { console.log(#{n}); } return n }
    public construct(Bool flag) {
        var Int n
        if (flag) { n = mark(2) } else { throw "stop" }
        this(mark(n + 1))
    }
}
'''
        self.check(source, support=item, expected='2\n3\n4\nbody\n3\n')
        self.check(source.replace('Item(true)', 'Item(false)'), support=item, thrown='stop')
        swapped = item.replace('n = mark(2) } else { throw "stop"', 'throw "stop" } else { n = mark(2)')
        self.check(source, support=swapped, thrown='stop')
        self.check(source.replace('Item(true)', 'Item(false)'), support=swapped, expected='2\n3\n4\nbody\n3\n')

        self.check(source, ('flow.unassigned', "local 'n' is not definitely assigned", (9, 19, 9, 20), (75, 76)),
                   support=item.replace('n = mark(2)', 'let x = mark(2)'), error_file='Item.flat')
        self.check(source, ('flow.unassigned', "local 'n' is not definitely assigned", (9, 19, 9, 20), (80, 81)),
                   support=item.replace('n = mark(2)', 'if (flag) { n = mark(2) }'), error_file='Item.flat')
        failing = item.replace('throw "stop"', 'throw fail(n)').replace(
            '    public construct(Bool', '    public static fail(Int n) -> String { return "stop" }\n    public construct(Bool')
        self.check(source, ('flow.unassigned', "local 'n' is not definitely assigned", (9, 53, 9, 54), (83, 84)),
                   support=failing, error_file='Item.flat')
        self.check(source, ('binding.constructor-before-base', 'uninitialized receiver', (6, 12, 10, 6), (44, 80)),
                   support=item.replace('throw "stop"', 'throw this'), error_file='Item.flat')

    def test_branch_setup_before_named_delegation(self):
        source = '''package probe
class Main {
    public static main() {
        let a = Item(true).value
        let b = Item(false).value
        external { console.log(#{a}, #{b}); }
    }
}
'''
        item = '''package probe
class Item {
    public construct(visible Int value, Int other) { external { console.log(#{other}); } }
    public static mark(Int n) -> Int { external { console.log(#{n}); } return n }
    public construct(Bool flag) {
        let x = mark(1)
        var Int n
        if (flag) { n = mark(2) } else { n = mark(3) }
        this(other: mark(4), value: mark(n + x))
    }
}
'''
        self.check(source, support=item, expected='1\n2\n4\n3\n4\n1\n3\n4\n4\n4\n3 4\n')
        self.check(source, ('flow.unassigned', "local 'n' is not definitely assigned", (9, 42, 9, 43), (80, 81)),
                   support=item.replace(' else { n = mark(3) }', ''), error_file='Item.flat')
        self.check(source, ('binding.constructor-before-base', 'uninitialized receiver', (5, 12, 10, 6), (39, 94)),
                   support=item.replace('n = mark(2)', 'n = this.value'), error_file='Item.flat')

    def test_throw_setup_through_native_prefix_into_conditional_delegation(self):
        source = '''package probe
class Main {
    public static main() {
        let a = Item(true, true).value
        let b = Item(true, false).value
        external { console.log(#{a}, #{b}); }
    }
}
'''
        item = '''package probe
class Item extends Base {
    visible Int marker = mark(4)
    public static mark(Int n) -> Int { external { console.log(#{n}); } return n }
    public construct(visible Int value) { external { console.log('body'); } }
    public construct(Bool flag, Int input) {
        if (flag) { this(mark(input)) } else { this(mark(input + 1)) }
    }
    public construct(Int input, Bool flag) {
        native Bool chosen
        external { chosen = #{flag}; console.log('native'); }
        this(chosen, input)
    }
    public construct(Bool ok, Bool flag) {
        var Int n
        if (ok) { n = mark(1) } else { throw "stop" }
        this(mark(n + 1), flag)
    }
}
'''
        base = '''package probe
class Base { public construct() { external { console.log('parent'); } } }
'''
        extra = [('Base.flat', base)]
        self.check(source, support=item, extra=extra,
                   expected='1\n2\nnative\n2\nparent\n4\nbody\n1\n2\nnative\n3\nparent\n4\nbody\n2 3\n')
        self.check(source.replace('Item(true, true)', 'Item(false, true)'), support=item, extra=extra, thrown='stop')

    def test_native_prefix_into_conditional_delegation(self):
        source = '''package probe
class Main {
    public static main() {
        let a = Item().value
        external { console.log(#{a}); }
    }
}
'''
        item = '''package probe
class Item extends Base {
    visible Int marker = mark(2)
    public static mark(Int n) -> Int { external { console.log(#{n}); } return n }
    public construct(visible Int value) { external { console.log('body'); } }
    public construct(Bool flag) {
        if (flag) { this(7) } else { this(8) }
    }
    public construct() {
        native Bool chosen
        external { chosen = true; console.log('setup'); }
        this(chosen)
    }
}
'''
        base = '''package probe
class Base { public construct() { external { console.log('parent'); } } }
'''
        self.check(source, support=item, extra=[('Base.flat', base)],
                   expected='setup\nparent\n2\nbody\n7\n')

    def test_concurrent_map_completion_boxes(self):
        packages = Path(__file__).resolve().parents[2]
        target = packages / 'Future/src/flat/future/Future.js.flat'
        method = target.read_text().split('    public static completeBool', 1)[1].split('\n    }', 1)[0]
        source = '''package probe
class Future<T> {
    visible var Bool completed
    native var Object resolveFunc
    public construct() {
        external js { #{resolveFunc} = value => console.log(typeof value, typeof #{completed}, #{completed}); }
    }
    public static class CompletableFuture<T> extends Future<T> { public construct() => super() }
    public static completeBoolMETHOD
    }
}
class Main {
    public static main() {
        let observation = Future.CompletableFuture<Bool>()
        Future.completeBool(observation, false)
        Future.completeBool(observation, true)
        let completion = Future.CompletableFuture<Bool>()
        Future.completeBool(completion, true)
        Future.completeBool(completion, false)
    }
}
'''.replace('METHOD', method)
        extra = [('Object.flat', 'package flat\nclass Object {}\n'),
                 ('Bool.flat', 'package flat/primitive\nclass Bool extends Object { public construct(public Bool value) { external js { console.log(#{value}); } } }\n')]
        self.check(source, extra=extra, expected='false\nobject boolean true\ntrue\nobject boolean true\n')

    def test_checked_bool_payload(self):
        source = '''package probe
class Main {
    public static once(Object x) -> Object { external { console.log('read'); } return x }
    public static read(Object input) -> Bool { return (Bool)once(input) }
    public static main() {
        let f = read(Bool(false))
        let t = read(Bool(true))
        external { console.log(#{f}, #{t}); }
    }
}
'''
        extra = [('Object.flat', 'package flat\nclass Object {}\n'),
                 ('Bool.flat', 'package flat/primitive\nclass Bool extends Object { public construct(public Bool value) {} }\n')]
        self.check(source, extra=extra, expected='read\nread\nfalse true\n')
        self.check(source.replace('(Bool)once', 'once'),
                   ('type.return', "Method 'read' cannot return", (4, 55, 4, 66), (33, 37)), extra=extra)
        wrong = source.replace('Bool(false)', 'Item()').replace("console.log('read');", '')
        self.check(wrong, support='package probe\nclass Item extends Object { visible Bool value = true }\n',
                   extra=extra, thrown='Invalid checked reference cast')
        # Simulate a foreign null at a non-null Object boundary.
        foreign_null = source.replace("console.log('read');", 'return null;')
        self.check(foreign_null, extra=extra, thrown='Cannot read properties of null')

    def test_conditional_delegation(self):
        source = '''package probe
class Main {
    public static main() {
        let a = Item(true).value
        let b = Item(false).value
        external { console.log(#{a}, #{b}); }
    }
}
'''
        item = '''package probe
class Item {
    public construct(visible Int value) { external { console.log('body'); } }
    public static mark(Int n) -> Int { external { console.log(#{n}); } return n }
    public construct(Bool text) {
        if (text) { this(mark(7)) } else { this(true, mark(8)) }
    }
    public construct(Bool present, Int input) {
        if (present) {
            var Int n = 0
            if (present) { n = input }
            this(n)
        } else { throw "missing" }
    }
}
'''
        self.check(source, support=item, expected='7\nbody\n8\nbody\n7 8\n')

        failing = source.replace('let a = Item(true).value', 'let a = Item(false, 9).value')
        self.check(failing, support=item, thrown='missing')

    def test_conditional_map_delegation(self):
        source = '''package probe
class Main {
    public static main() {
        let map = Table<Int>(true, 8)
        let result = Entry(map, false).value
        external { console.log(#{result}); }
    }
}
'''
        entry = '''package probe
class Entry {
    public construct(visible Int value) {}
    public construct(Object input, Bool text) {
        if (text) { this(7) } else { this((Table<Int>)input) }
    }
    public construct(Table<Int> map) {
        if (map.present) { let n = map.item; this(n) } else { throw "missing" }
    }
}
'''
        table = '''package probe
class Table<T> { public construct(visible Bool present, visible T item) {} }
'''
        extra = [('Entry.flat', entry), ('Table.flat', table)]
        self.check(source, extra=extra, expected='8\n')
        self.check(source.replace('true, 8', 'false, 8'), extra=extra, thrown='missing')
        self.check(source.replace('map, false', 'map, true'), extra=extra, expected='7\n')

        for cast, end_column, end_token in [('Table', 56, 43), ('Table<Bool>', 62, 46)]:
            invalid = entry.replace('(Table<Int>)input', f'({cast})input')
            self.check(source, ('type.call-no-match', "No overload of 'Entry'",
                                (5, 38, 5, end_column), (36, end_token)),
                       extra=[('Entry.flat', invalid), ('Table.flat', table)], error_file='Entry.flat')

    def test_conditional_delegation_rejections(self):
        source = '''package probe
class Main {
    public construct(visible Int value) {}
    public construct(Bool text) {
        if (text) { this(7) } else { this(false, 8) }
    }
    public construct(Bool flag, Int n) { this(n) }
    public static main() { let n = Main(true).value }
}
'''
        self.check(source.replace('this(7)', 'this(this.value)'),
                   ('binding.constructor-before-base', 'uninitialized receiver', (4, 12, 6, 6), (15, 43)))
        self.check(source.replace('this(7)', 'this(false, false)'),
                   ('type.call-no-match', "No overload of 'Main'", (5, 21, 5, 39), (26, 32)))

    def test_named_static_initializer(self):
        item = '''package probe
class Item {
    public construct(visible Int wildcard) {}
    public static wildcard(Int name, Int count = 2, Int description = 0) -> Item { return Item(name + count + description) }
}
'''
        source = '''package probe
class Main {
    visible Item arg = Item.wildcard(name: 7, description: 3)
    public static main() {
        let value = Main().arg.wildcard
        external { console.log(#{value}); }
    }
}
'''
        self.check(source, support=item, expected='12\n')

        self.check(source.replace('visible Item arg', 'static Item arg').replace('Main().arg', 'arg'),
                   support=item, expected='12\n')
        for invalid, span, tokens in (
            (source.replace('description:', 'wrong:'), (3, 47, 3, 55), (17, 20)),
            (source.replace('name: 7', 'name: false'), (3, 44, 3, 49), (15, 16)),
            (source.replace('name: 7, ', ''), (3, 24, 3, 53), (9, 17)),
        ):
            self.check(invalid, ('type.call-no-match', "No overload of 'wildcard'", span, tokens), support=item)

    def test_constructor_command_receiver(self):
        item = 'package probe\nclass Item { public construct(visible Int setupCommand) {} }\n'
        source = '''package probe
class Main {
    visible Item cliArgs = Item(7)
    visible Int cli
    public construct() { this.cli = this.cliArgs.setupCommand }
    public construct(Int cli) { this.cli = cli }
    public static main() {
        let value = Main().cli
        external { console.log(#{value}); }
    }
}
'''
        self.check(source, support=item, expected='7\n')
        unsafe = source.replace('    visible Int cli\n', '').replace(
            'this.cli = this.cliArgs.setupCommand', 'this(cliArgs.setupCommand)').replace(
            'construct(Int cli) { this.cli = cli }', 'construct(visible Int cli) {}')
        self.check(unsafe, ('binding.constructor-before-base', 'uninitialized receiver',
                            (4, 31, 4, 38), (20, 21)), support=item)

    def test_virtual_storage_omissions(self):
        item = 'package probe\nabstract data class Item { public abstract state() -> Bool }'
        remote = '''package probe
data class Remote extends Item {
    visible Bool flag
    visible Int key
    visible Box? ref
    private var Int cached = mark()
    public static mark() -> Int { external js { console.log('init'); } return 11 }
    public construct(Int value, private Bool enabled = true) {
        external js { console.log('parse'); }
        flag = enabled
        key = value
        ref = Box()
        cached = 42
    }
    override public state() -> Bool => enabled
    public cache() -> Int => cached
}
'''
        main = '''package probe
class Main {
    public static number() -> Int { external js { console.log('num'); } return 8 }
    public static truth() -> Bool { external js { console.log('bool'); } return true }
    public static show(Remote x) {
        let flag = x.flag
        let key = x.key
        let ref = x.ref
        let state = x.state()
        let cache = x.cache()
        external js { console.log(#{flag}, #{key}, #{ref} === null, #{state}, #{cache}); }
    }
    public static main() {
        show(Remote())
        show(Remote(flag: true))
        show(Remote(key: 9))
        show(Remote(ref: null))
        show(Remote(ref: Box()))
        show(Remote(key: number(), flag: truth()))
        show(Remote(7))
    }
}
'''
        box = ('Box.flat', 'package probe\nclass Box {}')
        self.check(main, support=item, extra=[box, ('Remote.flat', remote)], expected=(
            'init\nfalse 0 true false 11\ninit\ntrue 0 true false 11\ninit\nfalse 9 true false 11\n'
            'init\nfalse 0 true false 11\ninit\nfalse 0 false false 11\nnum\nbool\ninit\ntrue 8 true false 11\n'
            'init\nparse\ntrue 7 false true 42\n'))
        required = remote.replace('Box? ref', 'Box ref')
        required_first = required.replace('    visible Box ref\n', '').replace(
            '    visible Bool flag', '    visible Box ref\n    visible Bool flag')
        supplied = main.split('        show(Remote())')[0] + '        show(Remote(ref: Box()))\n    }\n}\n'
        self.check(supplied, support=item, extra=[box, ('Remote.flat', required_first)],
                   expected='init\nfalse 0 false false 11\n')
        for leaf, call in [(required, 'Remote()'), (required, 'Remote(flag: true, key: 2)'),
                           (required, 'Remote(true, 2, null)'), (remote, 'Remote(key: null)'),
                           (remote, 'Remote(enabled: true)'), (remote, 'Remote(bad: 2)')]:
            source = 'package probe\nclass Main { public static main() { let x = ' + call + ' } }'
            self.check(source, ('type.call-no-match', "No overload of 'Remote'", (2, 45, 2, 45 + len(call))),
                       support=item, extra=[box, ('Remote.flat', leaf)])

    def test_virtual_copy_storage_and_private_defaults(self):
        main = '''package probe
class Main {
    public static duplicate(Item value) -> Item => value.copy()
    public static main(String[] args) {
        let box = Box()
        let original = Remote(box)
        let next = duplicate(original)
        let key = next.id()
        let old = original.state()
        let fresh = next.state()
        let cache = next.cache()
        let stored = next.ref()
        external js { console.log(#{key}, #{old}, #{fresh}, #{cache}, #{stored} === #{box}, #{next} !== #{original}); }
    }
}
'''
        item = '''package probe
abstract data class Item {
    public abstract id() -> Int
    public abstract state() -> Bool
    public abstract cache() -> Int
    public abstract ref() -> Box
}
'''
        remote = '''package probe
data class Remote extends Item {
    visible Bool flag
    visible Box box
    public data_ignore var Int cached = 0
    public construct(Box value, private Bool enabled = true) {
        external js { console.log("parse"); }
        flag = enabled
        box = value
        cached = 42
    }
    override public id() -> Int => flag ? 7 : 0
    override public state() -> Bool => enabled
    override public cache() -> Int => cached
    override public ref() -> Box => box
}
'''
        extra = [('Box.flat', 'package probe\nclass Box {}'), ('Remote.flat', remote)]
        self.check(main, support=item, extra=extra, expected='parse\n7 true false 0 true true\n')

    def test_virtual_data_copy_async_cascade(self):
        array = '''package flat/datastruct/list
class Array<E> {
    public construct(visible E first) {}
    public async filterParallel(async predicate(E x, Int i, Array<E> array) -> Bool) -> E[] {
        predicate(first, 0, this)
        return this
    }
    public forEach(func(E x, Int i, Array<E> array)) => this { func(first, 0, this) }
    public map<Out>(func(E x, Int i, Array<E> array) -> Out) -> Out[] { return Array<Out>(func(first, 0, this)) }
    public async forEachAsync(async func(E x, Int i, Array<E> array)) => this { func(first, 0, this) }
}
'''
        item = 'package probe\nabstract data class Item { public abstract id() -> Int }'
        remote = '''package probe
data class Remote extends Item {
    visible Bool flag
    visible Int key
    public construct(Int value, private Bool enabled = true) {
        external { console.log("parse"); }
        flag = enabled
        key = value
    }
    override public id() -> Int => key
}
'''
        main = '''package probe
class Main {
    public async update(Item x) -> Bool { external { console.log("update"); } return true }
    public clear(Item x) { external { console.log("clear"); } }
    public async install(Item x) { external { await Promise.resolve(); globalThis.installed = #{x}; } }
    public async run(Item[] items) -> Item[] {
        return items.filterParallel({ update(_) }):forEach({ clear(_) }).map({ _.copy() }):forEachAsync({ install(_) })
    }
    public static async main() {
        let original = Remote(7)
        let next = Main().run(Array<Item>(original)).first
        let key = next.id()
        external { console.log(#{key}, #{next} !== #{original}, #{next} === globalThis.installed); }
    }
}
'''
        extra = [('Remote.flat', remote), ('Array.flat', array)]
        for call in ('.map(', '.map<Item>('):
            self.check(main.replace('.map(', call), support=item, extra=extra,
                       expected='parse\nupdate\nclear\n7 true true\n')
        self.check(main.replace('copy()', 'copy(1)'),
                   ('type.call-no-match', "No overload of 'map'", (7, 16, 7, 92), (62, 95)), item, extra=extra)

    def test_core_version_visibility(self):
        app = (CLI.parents[3] / 'Flat-Core/src/flat/App.flat').read_text()
        main = '''package probe
import flat/App
class Main {
    visible String version = "local"
    public static main() {
        let value = EXPR
        external { console.log(#{value}); }
    }
}
'''
        def check(expr, expected='', error=None, source=app):
            self.check(main.replace('EXPR', expr), error, expected=expected, extra=[('App.flat', source)])

        check('App.version', 'null\n')
        check('"v#{App.version}"', 'vnull\n')
        check('Main().version', 'local\n')
        check('App.name', error=('binding.inaccessible-field', "Field 'name' is not visible", (6, 21, 6, 29), (23, 26)))
        hidden = 'package flat\nclass App { private static String version = "secret" }'
        check('"v#{App.version}"', error=('binding.inaccessible-field', "Field 'version' is not visible",
                                         (6, 25, 6, 36), (23, 24)), source=hidden)
        getter = 'package flat\nclass App { public static String version => "42" }'
        check('"v#{App.version}"', 'v42\n', source=getter)
        shadow = main.replace('let value = EXPR', 'let App = Main()\n        let value = "v#{App.version}"')
        self.check(shadow, expected='vlocal\n', extra=[('App.flat', app)])

    def test_copy_receiver_and_source_order(self):
        source = '''package probe
class Main {
    public static make() -> Entry { external { console.log('receiver'); } return Entry(7, 0, 0) }
    public static mark(Int n) -> Int { external { console.log(#{n}); } return n }
    public static main() {
        let next = make().copy(last: mark(3), middle: mark(2))
        let a = next.first
        let b = next.middle
        let c = next.last
        external { console.log(#{a}, #{b}, #{c}); }
    }
}
'''
        entry = ('package probe\ndata class Entry { public construct(visible Int first, '
                 'visible Int middle, visible Int last) {} }\n')
        self.check(source, extra=[('Entry.flat', entry)], expected='receiver\n3\n2\n7 2 3\n')
        for invalid in (entry.replace('data class', 'class'), entry.replace('visible Int first', 'private Int first')):
            self.check(source, ('type.call-no-match', "No overload of 'copy'", (6, 20, 6, 63), (53, 73)),
                       extra=[('Entry.flat', invalid)])

    def test_nested_data_copy(self):
        source = '''package probe
class Main {
    public static main() {
        let sources = Table<Source>(Pair<Source>(Source(2, null, Items<Binary>(Binary(7, null)))))
        let updated = sources.mapValues({
            let source = _x.value
            let outDirectory = source.outDirectory
            let outFile = source.outFile
            let updatedSource = source.copy(
                outDirectory: outDirectory,
                outFile: outFile,
                binaries: source.binaries.map({
                    return _x.value != null ? _x : _x.copy(value: outDirectory + (outFile ? outFile : 0))
                })
            )
            return updatedSource
        })
        let result = updated.entry.value.binaries.item.value
        let name = updated.entry.value.binaries.item.name
        external { console.log(#{name}, #{result}); }
    }
}
'''
        extra = [
            ('Table.flat', '''package probe
class Table<V> { public construct(visible Pair<V> entry) {} public mapValues<Out>(func(Pair<V> x) -> Out) -> Table<Out> { return Table<Out>(Pair<Out>(func(entry))) } }
'''),
            ('Pair.flat', '''package probe
class Pair<V> { public construct(visible V value) {} }
'''),
            ('Items.flat', '''package probe
class Items<T> { public construct(visible T item) {} public map<Out>(func(T x) -> Out) -> Items<Out> { return Items<Out>(func(item)) } }
'''),
            ('Binary.flat', '''package probe
data class Binary { public construct(visible Int name, visible Int? value) {} }
'''),
            ('Source.flat', '''package probe
data class Source { public construct(visible Int outDirectory, visible Int? outFile, visible Items<Binary> binaries) {} }
'''),
        ]
        self.check(source, extra=extra, expected='7 2\n')
        self.check(source.replace('copy(value:', 'copy(other:'),
                   ('type.call-no-match', "No overload of 'mapValues'", (5, 23, 17, 11), (48, 127)), extra=extra)

    def test_single_parent_guard(self):
        source = '''package probe
class Main {
    public static check(File file) -> Bool {
        if (file.exists) {
            if (file.isDirectory) return true
        } else {
            let parent = file.getParent()
            if (parent && parent.isDirectory) return file.mkdir()
        }
        return false
    }
    public static main() {
        let root = File(true, true)
        let a = check(root)
        let b = check(File(true, false))
        let c = check(File(false, false))
        let d = check(File(false, false, File(false, false)))
        let e = check(File(false, false, root))
        external { console.log(#{a}, #{b}, #{c}, #{d}, #{e}); }
    }
}
'''
        file = '''package probe
class File {
    public construct(visible Bool exists, visible Bool isDirectory, visible File? owner = null) {}
    public getParent() -> File? { external { console.log('parent'); } return owner }
    public mkdir() -> Bool { external { console.log('mkdir'); } return true }
}
'''
        extra = [('File.flat', file)]
        self.check(source, extra=extra, expected='parent\nparent\nparent\nmkdir\ntrue false false false true\n')
        self.check(source.replace('parent && parent.isDirectory', 'file.getParent().isDirectory'),
                   ('binding.unresolved-member', "Unknown member 'isDirectory'", (8, 17, 8, 45), (43, 50)), extra=extra)

    def test_explicit_pair_callback_casts(self):
        source = '''package probe
class Main {
    public static copy(Table<Int,Object> source, Table<Int,Object> dest) {
        source.forEach((Pair<Int,Object> pair) => {
            let Table<Int,Object> other = (Table<Int,Object>)pair.value
            let Table<Int,Object> existing = (Table<Int,Object>)dest[pair.key]
            dest[pair.key] = pair.value
        })
    }
    public static main() {
        let inner = Table<Int,Object>(Pair<Int,Object>(1, Object()))
        let dest = Table<Int,Object>(Pair<Int,Object>(1, inner))
        copy(Table<Int,Object>(Pair<Int,Object>(1, inner)), dest)
        let value = dest[1]
        external { console.log(#{value} === #{inner}); }
    }
}
'''
        table = '''package probe
class Table<K,V> extends Object {
    public construct(visible Pair<K,V> entry) {}
    public forEach(func(Pair<K,V> x, Int i, Table<K,V> map)) => this { func(entry, 0, this) }
    public containsKey(K key) -> Bool => false
    this[K key] -> V { get { return entry.value } set { entry.value = value; } }
}
'''
        extra = [('Table.flat', table), ('Pair.flat', 'package probe\nclass Pair<K,V> { public construct(public K key, public V value) {} }\n'),
                 ('Object.flat', 'package flat\nclass Object {}\n')]
        self.check(source, extra=extra, expected='true\n')
        cast = source.replace('Table<Int,Object> other = (Table<Int,Object>)', 'Box<Int> other = (Box<Int>)')
        for declaration in ('class Box<reified T> extends Object {}', 'trait Box<T> {}'):
            self.check(cast, ('type.call-no-match', "No overload of 'forEach'", (4, 9, 8, 11), (26, 92)),
                       extra=[*extra, ('Box.flat', 'package probe\n' + declaration + '\n')])
        implemented = table.replace('extends Object {', 'extends Object implements Sequence<Pair<K,V>> {').replace(
            'public forEach(func(Pair<K,V> x, Int i, Table<K,V> map)) => this { func(entry, 0, this) }',
            'override public forEach(func(Pair<K,V> x, Int i, Sequence<Pair<K,V>> map)) -> Int { func(entry, 0, this); return 1 }')
        sequence = 'package probe\ntrait Sequence<T> { public forEach(func(T x, Int i, Sequence<T> list)) -> Int => 2 }\n'
        self.check(source, extra=[('Table.flat', implemented), ('Sequence.flat', sequence), *extra[1:]], expected='true\n')
        self.check(source.replace('(Table<Int,Object>)', '(Table)'),
                   ('type.call-no-match', "No overload of 'forEach'", (4, 9, 8, 11), (26, 86)), extra=extra)

    def test_sort_score_narrowing(self):
        source = '''package probe
class Main {
    public static main() {
        let value = File(2).sort({
            var Int first = 0
            var Int second = 0
            if (first == second) {
                first = (Int)_a.howMany()
                second = (Int)_b.howMany()
            }
            return second - first
        })
        external { console.log(#{value}); }
    }
}
'''
        file = '''package probe
class File {
    public construct(visible Int score) {}
    public howMany() -> Long => score
    public sort(comparator(File a, File b) -> Int) -> Int { return comparator(this, File(5)) }
}
'''
        extra = [('File.flat', file)]
        self.check(source, extra=extra, expected='3\n')
        self.check(source.replace('(Int)', ''), ('type.call-no-match', "No overload of 'sort'",
                                               (4, 21, 12, 11), (14, 60)), extra=extra)

    def test_generic_callback_named_fallback(self):
        source = '''package probe
class Main {
    public static main() {
        let values = File<Int>(2)
        let first = values.findIndex({ _ == 2 }, defaultReturnValue: 4)
        let second = values.findIndex({ _ == 3 }, defaultReturnValue: 4)
        external { console.log(#{first}, #{second}); }
    }
}
'''
        search = '''package probe
class File<T> {
    public construct(visible T item) {}
    public findIndex(condition(T x) -> Bool, Int defaultReturnValue = -1) -> Int {
        if (condition(item)) return 0
        return defaultReturnValue
    }
}
'''
        extra = [('File.flat', search)]
        self.check(source, extra=extra, expected='0 4\n')
        for parameter in ('Int ignored = 0, Int', 'lazy Int'):
            variant = search.replace('Int defaultReturnValue', parameter + ' defaultReturnValue')
            self.check(source, extra=[('File.flat', variant)], expected='0 4\n')
        reordered = source.replace('defaultReturnValue: 4', 'defaultReturnValue: 4, ignored: 1')
        self.check(reordered, extra=[('File.flat', search.replace('Int defaultReturnValue',
                                                                  'Int ignored, Int defaultReturnValue'))],
                   expected='0 4\n')
        self.check(source.replace('let values = File<Int>(2)', 'let File<Int>? values = null'),
                   ('type.call-receiver', "Cannot call 'findIndex'", (5, 21, 5, 27), (23, 24)), extra=extra)
        self.check(source.replace('_ == 2', 'defaultReturnValue == 2'),
                   ('type.call-no-match', "No overload of 'findIndex'", (5, 21, 5, 89), (24, 38)), extra=extra)
        for invalid in (source.replace('_ == 2', '_ +  2'), source.replace('defaultReturnValue:', 'unknownReturnValue:')):
            self.check(invalid, ('type.call-no-match', "No overload of 'findIndex'",
                                 (5, 21, 5, 72), (24, 38)), extra=extra)

    def test_canonical_text_match(self):
        source = '''package probe
class Main {
    public static read(String input) -> String { external { console.log(1); } return input }
    public static select(String input) -> Int {
        match read(input) {
            "js" => "es6" => return 1
        }
        return 0
    }
    public static main() {
        let a = select("js")
        let b = select("es6")
        let c = select("other")
        external { console.log(#{a}, #{b}, #{c}); }
    }
}
'''
        text = '''package flat
class String {
    visible native String data
    public construct(native String text) { data = text }
    public equals(String other) -> Bool => data == other.data
}
'''
        extra = [('String.flat', text)]
        self.check(source, extra=extra, expected='1\n1\n1\n1 1 0\n')
        self.check(source.replace('"js" =>', 'false =>'),
                   ('binding.match-label-type', 'Expected a String match label',
                    (6, 13, 6, 18), (38, 39)), extra=extra)

        # The synthetic selector must not hide a user local or affect the next match.
        scoped = '''package probe
class Main {
    public static select(String input) -> Int {
        let matchText = 41
        var index = 0
        match input {
            "js" => index = 1
        }
        match index {
            1 => return matchText + 1
        }
        return matchText
    }
    public static main() {
        let a = select("js")
        let b = select("other")
        external { console.log(#{a}, #{b}); }
    }
}
'''
        self.check(scoped, extra=extra, expected='42 41\n')

    def test_block_filter_inputs(self):
        source = '''package probe
class Main {
    public static main() {
        let hit = Item(1).filter({
            let type = _.type
            return type != Item.Type.WHITESPACE && type != Item.Type.COMMENT
        })
        external js { console.log(#{hit}); }
    }
}
'''
        item = '''package probe
data class Item {
    visible Int type
    public filter(keep(Item x) -> Bool) -> Bool { return keep(this) }
    class Type {
        visible static Int WHITESPACE = 6
        visible static Int COMMENT = 5
    }
}
'''
        self.check(source, support=item, expected='true\n')
        self.check(source.replace('Item(1)', 'Item(6)'), support=item, expected='false\n')
        for bad in ('_.missing', '_.type.type'):
            self.check(source.replace('_.type', bad),
                       ('type.call-no-match', "No overload of 'filter'", (4, 19, 7, 11),
                        (14, 46 if bad == '_.missing' else 48)), support=item)

    def test_nullable_filter_predicate(self):
        source = '''package probe
class Main {
    public static main() {
        let yes = Item(Args(true))
        let no = Item(Args(false))
        let missing = Item(null)
        let a = yes.filter({ _.args?.isNotEmpty })
        let b = no.filter({ _.args?.isNotEmpty })
        let c = missing.filter({ _.args?.isNotEmpty })
        external { console.log(#{a}, #{b}, #{c}); }
    }
}
'''
        item = '''package probe
class Item {
    public construct(visible Args? args) {}
    public filter(keep(Item x) -> Bool) -> Bool { return keep(this) }
}
'''
        extra = [('Args.flat', 'package probe\nclass Args { public construct(visible Bool isNotEmpty) {} }\n')]
        self.check(source, ('type.call-no-match',
                            "No overload of 'filter' accepts the supplied receiver and arguments",
                            (7, 17, 7, 51), (41, 53)), support=item, extra=extra)
        self.check(source, support=item.replace('-> Bool', '-> Bool?'), extra=extra,
                   expected='true false null\n')
        self.check(source.replace('isNotEmpty }', 'isNotEmpty ?: false }'),
                   support=item, extra=extra, expected='true false false\n')

    def test_nullable_error_message(self):
        source = '''package probe
class Main {
    static Logger log = Logger()
    static report(Item e) {
        log.error(e.message ?: e.toString())
    }
    public static main() { report(Item("failure")); report(Item(null)) }
}
'''
        item = '''package probe
class Item {
    public construct(visible String? message) {}
    public toString() -> String => "Item"
}
'''
        logger = '''package probe
class Logger {
    public error(lazy String value, Bool: newLine = true) { external { console.log(#{value}); } }
}
'''
        extra = [('Logger.flat', logger)]
        self.check(source, support=item, extra=extra, expected='failure\nItem\n')
        self.check(source.replace('e.message ?: e.toString()', 'e.message'),
                   ('type.call-no-match', "No overload of 'error' accepts the supplied receiver and arguments",
                    (5, 9, 5, 12), (19, 20)), support=item, extra=extra)

    def test_foreach_guard(self):
        source = '''package probe
class Main {
    public construct(Item? input) {
        let map = input
        let items = [1, 2]
        if (map) {
            for (i in items) {
                use(i, map)
            }
            use(3, map)
        }
    }
    use(Int i, Item item) { external { console.log(#{i}); } }
    public static main() { let m = Main(Item()) }
}
'''
        self.check(source, expected='1\n2\n3\n')
        self.check(source.replace('let map', 'var map'),
                   ('type.call-no-match', "No overload of 'use'", (8, 17, 8, 28), (37, 43)))

    def test_invalid_index_in_structured_cast_assignment(self):
        source = '''package probe
class Main {
    public static main() {
        var Int n = 1; if (true) { n = (Int)n[0]; }
    }
}
'''
        self.check(source, ('semantic.primitive-expression', 'Array access requires an array receiver',
                            (4, 40, 4, 49)))

    def test_guarded_index_after_assignment(self):
        source = '''package probe
class Main {
    Int target = 0
    public construct(Table<Int> input) {
        let Table<Int>? map = true ? input : null
        if (map) {
            let Int n = (Int)map[1]
            target = target ?: 0
            target = fallback((Int)map[2])
            external { console.log(#{n}, #{target}); }
        }
    }
    fallback(Int n) -> Int => n
    public static main() { let m = Main(Table<Int>()) }
}
'''
        table = '''package probe
class Table<T> {
    public construct() {}
    this[Int key] -> Int { get { return key + 41 } }
}
'''
        direct = source.replace('fallback((Int)map[2])', '(Int)map[2]')
        self.check(direct, support=table, expected='42 43\n')
        self.check(direct.replace('let Table', 'var Table'),
                   ('semantic.primitive-expression', 'Array access requires an array receiver',
                    (9, 22, 9, 33), (55, 62)), support=table)

        self.check(source, support=table, expected='42 43\n')
        self.check(source.replace('let Table', 'var Table'),
                   ('semantic.primitive-expression', 'Array access requires an array receiver',
                    (9, 31, 9, 42), (57, 64)), support=table)

        text = [('String.flat', 'package flat\nclass String { public construct(native String text) {} }\n')]
        source = source.replace('package probe', 'package probe\nimport flat/String')
        source = source.replace('map[1]', 'map["a"]').replace('map[2]', 'map["b"]')
        table = table.replace('package probe', 'package probe\nimport flat/String')
        table = table.replace('Int key', 'String key').replace('key + 41', '42')
        self.check(source, support=table, expected='42 42\n', extra=text)
        self.check(source.replace('map["b"]', 'map[false]'),
                   ('semantic.primitive-expression', "Argument 0 of 'primitive:Bool' is incompatible",
                    (10, 31, 10, 46), (61, 68)), support=table, extra=text)

    def test_indexed_object_cast(self):
        source = '''package probe
import flat/String
class Main {
    String target
    public construct(Table<Int> input) {
        let Table<Int>? map = true ? input : null
        if (map) {
            let String n = (String)map["a"]
            target = target ?: n
            target = fallback((String)map["b"])
            external { console.log(#{n} !== #{target}); }
        }
    }
    fallback(String n) -> String => n
    public static main() { let m = Main(Table<Int>()) }
}
'''
        table = '''package probe
import flat/String
import flat/Object
class Table<T> {
    public construct() {}
    this[String key] -> Object { get { return key } }
}
'''
        support = [('String.flat', 'package flat\nclass String extends Object { public construct(native String text) {} }\n'), ('Object.flat', 'package flat\nclass Object {}\n')]
        self.check(source, support=table, expected='true\n', extra=support)
        self.check(source.replace('map["b"]', 'map[false]'),
                   ('semantic.primitive-expression', "Argument 0 of 'primitive:Bool' is incompatible",
                    (10, 31, 10, 49), (59, 66)), support=table, extra=support)

    def test_data_initializer_order(self):
        source = '''package probe
class Main {
    public static main() {
        let a = Item().last
        let b = Item(first: 8).last
        let c = Item(true).last
        let d = Item("direct").last
        external js { console.log(#{a}, #{b}, #{c}, #{d}); }
    }
}
'''
        item = '''package probe
data class Item {
    visible Int first = mark(1)
    private Int middle = mark(2)
    visible Int last = mark(3)
    public static mark(Int n) -> Int { external js { console.log(#{n}); } return n }
    public construct(Bool flag) { this(first: 7) }
    public construct(String text) { external js { console.log('direct'); } }
}
'''
        effects = '1\n2\n3\n2\n3\n2\n3\n1\n2\n3\ndirect\n'
        self.check(source, support=item, expected=effects + '3 3 3 3\n')
        # A contextual construction can read the receiver, unlike a bare
        # initializer name. It must see prior stores, not allocation setup.
        boxed = item.replace('Int last = mark(3)', 'Box last = Box(this.first)')
        self.check(source.replace('.last', '.last.value'), support=boxed,
                   extra=[('Box.flat', 'package probe\nclass Box { public construct(visible Int value) {} }')],
                   expected='1\n2\n2\n2\n1\n2\ndirect\n1 8 7 1\n')
        self.check(source, ('binding.unresolved-reference', "Unknown local 'first'", (5, 24, 5, 29)),
                   support=item.replace('mark(3)', 'first'), error_file='Item.flat')
