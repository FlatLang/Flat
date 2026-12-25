"""Exercise exact index keys and replay the production optional-owner predicate."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
ADAPTER = PACKAGE.parent / 'Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveStringAdapter.flat'
BASE = '''package probe
class Buffer {
    var Int left = 1
    var Int right = 2
    this[Int i] -> Int { get { return left; } set { left = value; } }
'''
SECOND = 'this[Bool f] -> Int { get { return right; } set { right = value; } }'
WRITE = '''let b = Buffer()
        b[4] = 8
        b[true] = 9
        let x = b[4]
        let y = b[true]
        external { console.log(#{x}, #{y}); }'''
ARG = 'let x = Main.take(Buffer()[true])\n external { console.log(#{x}); }'


class IndexerSelection(unittest.TestCase):
    def check_sources(self, source, model, expected=None, error=None, derived=None):
        with tempfile.TemporaryDirectory() as tmp:
            model_name = 'ZBuffer' if 'class ZBuffer' in model else 'Buffer'
            if derived:
                model_name = 'Array' if 'class Array<' in model else 'ZBase'
            main, other = Path(tmp, 'Main.flat'), Path(tmp, model_name + '.flat')
            main.write_text(source)
            other.write_text(model)
            files = [main, other]
            if derived:
                layers = derived if isinstance(derived, dict) else {'Child': derived}
                for name, text in layers.items():
                    child = Path(tmp, name + '.flat')
                    child.write_text(text)
                    files.insert(-1, child)
            for order in (files, files[::-1]):
                first = order[0]
                with self.subTest(first=first.name, error=error, expected=expected):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', *order,
                                          '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                         cwd=tmp, text=True, capture_output=True, timeout=90)
                    log = run.stdout + run.stderr
                    if error:
                        self.assertEqual(run.returncode, 1, log[-800:])
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['cleanupSettled'])
                        self.assertEqual(report['diagnosticCount'], 1)
                        self.assertFalse(report['cancelled'])
                        if derived and error.startswith('binding.'):
                            self.assertTrue(report['complete'])
                            record, = report['records']
                            self.assertEqual(record['code'], error)
                            self.assertEqual(Path(record['source']).resolve(), main.resolve())
                            self.assertEqual(record['range'], dict(startLine=6, startColumn=2, endLine=6,
                                                                   endColumn=18, startTokenIndex=17, endTokenIndex=25))
                            self.assertIn('nullable:primitive:Int -> primitive:Int', record['message'])
                        elif derived:
                            self.assertFalse(report['complete'])
                            self.assertEqual(report['records'], [])
                            self.assertTrue(report['terminalFailure'].endswith(': ' + error), report)
                        else:
                            self.assertIn(error, str(report))
                    else:
                        self.assertEqual(run.returncode, 0, log[-1000:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)

    def inherited(self, body, expected=None, error=None, child='', slots=None, extra='', parent='ZBase'):
        if slots is None:
            slots = '''var Int n = 3
    this[Int i] -> Int? {
        get { return n == 3 ? null : n; }
        set(Int v) { n = v + 1; }
    }'''
        main = 'package probe\nclass Main {\n' + extra + '\n public static main() {\n let x = Child()\n ' + body + '\n }\n}'
        base = 'package probe\nclass ' + parent.split('<')[0] + ('<T>' if '<' in parent else '') + ' {\n ' + slots + '\n}'
        derived = 'package probe\nclass Child extends ' + parent + ' {\n ' + child + '\n}'
        self.check_sources(main, base, expected, error, derived)

    def test_inherited_storage(self):
        self.inherited('''let miss = x[0] == null
        x[0] = 4
        let Int? first = x[0]
        let Int z = x[0] = 8
        let Int? y = x[0]
        external { console.log(#{miss}, #{first}, #{z}, #{y}); }''', 'true 5 8 9\n')
        self.inherited('let Int y = x[0]', error='binding.local-initializer-type')
        self.inherited('x[0] = null', error="Argument 1 of 'null' is incompatible with 'primitive:Int'")
        self.inherited('let z = x[0] = null', error="Indexed assignment cannot convert 'null' to 'primitive:Int'")

    def test_inherited_effects(self):
        slots = '''var Int n = 3
    this[Int i] -> Int {
        get { external { console.log("G"); }
            return n; }
        set(Int v) { external { console.log("S"); }
            n = v + 1; }
    }'''
        extra = '''public static recv(Child x) -> Child { external { console.log("R"); }
        return x; }
    public static key() -> Int { external { console.log("K"); }
        return 0; }
    public static rhs() -> Int { external { console.log("V"); }
        return 8; }'''
        self.inherited('''Main.recv(x)[Main.key()] = Main.rhs()
        let Int z = Main.recv(x)[Main.key()] = Main.rhs()
        Main.recv(x)[Main.key()] += Main.rhs()
        let y = x[0]
        external { console.log(#{z}, #{y}); }''',
                       'R\nK\nV\nS\n' * 2 + 'R\nK\nG\nV\nS\nG\n8 18\n', slots=slots, extra=extra)

    def test_inherited_selection(self):
        writable = 'var Int n = 3\n this[Long i] -> Int { get { return n; } set { n = value; } }\n'
        readonly = 'this[Int i] => 55\n'
        read = 'let y = x[0]\n external { console.log(#{y}); }'
        for slots, child, expected in [(writable + readonly, '', '55\n'),
                                       (writable.replace('Long', 'Int'), 'this[Long i] => 78\n', '78\n')]:
            self.inherited(read, expected, slots=slots, child=child)
            for prefix in ('', 'let z = '):
                self.inherited(prefix + 'x[0] = 8', error='Indexed receiver does not declare a setter',
                               slots=slots, child=child)
        self.inherited(read, '3\n', slots=writable + 'private ' + readonly)
        self.inherited(read, error="Argument 0 of 'primitive:Int' is incompatible with 'primitive:Bool'",
                       child='this[Bool b] -> Int { get { return 7; } }')
        self.inherited('''let key = true
        let y = Main.take(x[key])
        external { console.log(#{y}); }''', '3\n', slots=writable.replace('Long', 'Int') + 'this[Bool f] => this[7]\n',
                       extra='public static take(Int v) -> Int => v')

    def test_inherited_application(self):
        slots = '''var T n
    this[T i] -> T? { get { return n; } set(T v) { n = v; } }'''
        self.inherited('''x[1] = 4
        let Int z = x[2] = 8
        let Int? y = x[0]
        external { console.log(#{z}, #{y}); }''', '8 8\n', slots=slots, parent='ZBase<Int>')
        self.inherited('x[1] = null', error="Argument 1 of 'null' is incompatible with 'primitive:Int'",
                       slots=slots, parent='ZBase<Int>')

    def caller(self, body, statement, **checks):
        self.check_sources('package probe\nclass Main { public static take(Int n) -> Int => n\n'
                           ' public static main() { ' + statement + ' } }', BASE + body + '\n}', **checks)

    def test_write(self):
        self.caller(SECOND, WRITE, expected='8 9\n')
        self.caller(SECOND, WRITE.replace('b[true] =', 'let z = b[true] ='), expected='8 9\n')
        self.caller(SECOND, WRITE.replace('= 9', '= false'), error="Argument 1 of 'primitive:Bool'")
        self.caller(SECOND, WRITE.replace('[true] =', '[null] ='), error="Argument 0 of 'null'")
        self.caller('this[Bool f] => this[7]', WRITE, error='Indexed receiver does not declare a setter')

    def test_conversion_does_not_borrow_setter(self):
        model = BASE.replace('this[Int i]', 'this[Long i]') + 'this[Int i] => 2\n}'
        for prefix in ('', 'let assigned = '):
            self.check_sources('package probe\nclass Main { public static main() { let b = Buffer()\n'
                               + prefix + 'b[4] = 9\n} }', model, error='Indexed receiver does not declare a setter')

    def test_typed_argument(self):
        self.caller('this[Bool f] => this[7]', ARG, expected='1\n')
        self.caller('this[Bool f] => false', ARG, error="No overload of 'take'")

    def test_late_typed_argument(self):
        for result, checks in [('this[7]', dict(expected='1\n')), ('false', dict(error="No overload of 'take'"))]:
            self.check_sources('package probe\nclass Main { public static take(Int n) -> Int => n\n'
                               ' public static main() { ' + ARG.replace('Buffer', 'ZBuffer') + ' } }',
                               BASE.replace('Buffer', 'ZBuffer') + 'this[Bool f] => ' + result + '\n}', **checks)

    def test_nonliteral_readiness(self):
        model = '''package probe
class ZBuffer {
    this[Int i] -> Int { get { return i; } }
    this[Bool f] => this[7]
}'''
        for params, init, key, arg in [('Bool key', '', 'key', 'true'),
                                       ('', 'let key = true', 'key', ''),
                                       ('Bool key', 'let alias = key', 'alias', 'true'),
                                       ('', 'let ZBuffer = ZBuffer()\n let key = true', 'key', '')]:
            receiver = 'ZBuffer' if 'let ZBuffer' in init else 'ZBuffer()'
            main = '''package probe
class Main {
    public static take(Int n) -> Int => n
    public static read(PARAMS) -> Int {
        INIT
        return Main.take(RECEIVER[KEY])
    }
    public static main() { let n = Main.read(ARG)
        external { console.log(#{n}); } }
}'''.replace('PARAMS', params).replace('INIT', init).replace('RECEIVER', receiver).replace('KEY', key).replace('ARG', arg)
            with self.subTest(init=init):
                self.check_sources(main, model, expected='7\n')
        duplicate = main.replace('read()', 'read(Int key)', 1).replace('Main.read()', 'Main.read(4)')
        self.check_sources(duplicate, model, error="Duplicate local 'key'")

    def test_independent_index_reads(self):
        def unit(name, peer, entry):
            return ('package probe\nclass ' + name + ' { ' + slots + '\n public static read(Bool key) -> Int { return '
                    + peer + '()[key]; }\n' + entry + ' }')

        for slots in ('this[Int i] => i\n this[Bool f] -> Int { get { return 7; } }',
                      'this[Bool f] -> Int { get { return 7; } } this[Int i] => i\n'):
            with self.subTest(slots=slots):
                self.check_sources(unit('Main', 'ZBuffer', '''public static main() { let a = Main.read(true)
                    let b = ZBuffer.read(false)
                    external { console.log(#{a}, #{b}); } }'''), unit('ZBuffer', 'Main', ''), expected='7 7\n')

    def test_readiness_snapshot(self):
        text = (ADAPTER.parent / 'PrimitiveClassPartitionBinder.flat').read_text()
        body = text.split('    readinessKey(', 1)[1].split('    awaitInExpression(', 1)[0]
        start = body.index('let expression = typed.expression')
        snapshot = body[start:body.index('\n        }', start)]
        model = '''package probe
class Type { public construct(visible Int value) {} }
class Expression { public construct(visible Type semanticType) {} }
class Result { public construct(visible Expression? expression) {} }
'''
        main = '''package probe
class Main {
    public static key(Result typed) -> Type? {
        SNAPSHOT
        return null
    }
    public static main() {
        let hit = key(Result(Expression(Type(1)))) != null
        let miss = key(Result(null)) != null
        external { console.log(#{hit}, #{miss}); }
    }
}'''
        self.check_sources(main.replace('SNAPSHOT', snapshot), model, expected='true false\n')
        self.check_sources(main.replace('SNAPSHOT', 'if (typed.expression) return typed.expression.semanticType'),
                           model, error="Unknown member 'semanticType'")

    def test_private(self):
        for body in (SECOND, 'this[Bool f] => 3'):
            self.caller('private ' + body, 'let x = Buffer()[true]', error="Argument 0 of 'primitive:Bool'")
        self.caller('private ' + SECOND, WRITE, error="Argument 0 of 'primitive:Bool'")
        self.caller('private ' + SECOND + '\n public read() -> Int => this[true]',
                    ARG.replace('Buffer()[true]', 'Buffer().read()'), expected='2\n')

    def test_indexer_cycles(self):
        for body in ('public static main() { let x = Child()[1] }',
                     'public static read(Child x) -> Int { return x[1]; } public static main() {}'):
            # The ordinary hierarchy seal rejects the cycle before readiness or binding.
            self.check_sources('package probe\nclass Main { ' + body + ' }',
                               'package probe\nclass ZBase extends Child {}',
                               error='Invalid source component hierarchy',
                               derived='package probe\nclass Child extends ZBase {}')
            # The canonical Array graph omits its explicit source superclass.
            self.check_sources('package probe\nimport flat/datastruct/list/Child\nclass Main { ' + body + ' }',
                               'package flat/datastruct/list\nclass Array<T> extends Child {}',
                               error='Cyclic indexer inheritance',
                               derived='package flat/datastruct/list\nclass Child extends Array<Int> {}')

    def test_deep_indexer_chain(self):
        names = ['Child'] + [f'Layer{i}' for i in range(32)] + ['ZBase']
        layers = {name: f'package probe\nclass {name} extends {parent} {{}}'
                  for name, parent in zip(names, names[1:])}
        self.check_sources('''package probe
class Main { public static main() { let y = Child()[1]
    external { console.log(#{y}); } } }''', 'package probe\nclass ZBase { this[Int i] => i\n}',
                           expected='1\n', derived=layers)

    def test_private_shadow(self):
        slots = '''var Int n = 3
    this[Int i] -> Int { get { return n; } set { n = value; } }'''
        child = '''var Int other = 99
    private this[Int i] -> Int { get { return other; } set { other = value; } }
    public local() -> Int => this[1]'''
        self.inherited('''x[1] = 7
        let y = x[1]
        let z = x.local()
        external { console.log(#{y}, #{z}); }''', '7 99\n', child=child, slots=slots)
        self.inherited('let y = x[1]', slots=slots.replace('this[', 'private this['),
                       error='Array access requires an array or indexed class receiver')

    def test_primary_nullable_owner(self):
        text = (ADAPTER.parent / 'PrimitiveIndexLookup.flat').read_text()
        start = text.index('            for (candidate in signatures)')
        lookup = text[start:text.index('            if (!context)', start)]
        model = '''package probe
class Instance {}
class UserClassSemanticType { public construct(visible Int id) {} public value() -> Int => id }
class Kind { visible String symbolKind => "array-getter" }
class CallableSignature {
    visible Kind identity => Kind()
    public construct(visible UserClassSemanticType? ownerType) {}
    visible Instance? ownerGenericDeclaration => null
    public instantiateReceiver(Instance arg) -> CallableSignature => this
}
'''
        main = '''package probe
class Main {
    public static find(CallableSignature[] signatures, UserClassSemanticType owner, Instance? instance) -> CallableSignature? {
LOOKUP
        return null
    }
    public static main() {
        let owner = UserClassSemanticType(1)
        let hit = CallableSignature(owner)
        let miss = CallableSignature(UserClassSemanticType(2))
        let absent = CallableSignature(null)
        let a = find([absent, miss, hit], owner, null)
        let b = find([absent, miss], owner, null) == null
        external { console.log(#{a} === #{hit}, #{b}); }
    }
}'''
        self.check_sources(main.replace('LOOKUP', lookup), model, expected='true true\n')

    def test_parent_nullable_syntax(self):
        text = (ADAPTER.parent / 'PrimitiveIndexLookup.flat').read_text()
        lookup = text[text.index('        let syntax ='):text.index('        let formals =')]
        model = '''package probe
class UserClassSemanticType { public construct(visible Int id) {} }
class Exception { public construct(String message) {} }
class Identity { visible String value => "owner" }
class Path { public contains(String key) -> Bool => false public add(String key) {} }
class Arguments { visible Bool isEmpty => true }
class Edge { public typeArguments() -> Arguments => Arguments() }
class Syntax { public construct(visible String? parentName, visible Edge? parentType) {} visible Int range => 1 }
class Context {
    public construct(visible Syntax? node) {}
    public classFor(Identity identity) -> Syntax? => node
    public scopeFor(Identity identity) -> Context => this
    public resolve(String name, Int range) -> Int => range
}'''
        main = '''package probe
class Main {
    public static find(Context context, Identity identity) -> UserClassSemanticType? {
        let path = Path()
LOOKUP
        return null
    }
    public static main() {
        let a = find(Context(null), Identity()) == null
        let b = find(Context(Syntax("Base", null)), Identity()) != null
        let c = find(Context(Syntax(null, null)), Identity()) == null
        external { console.log(#{a}, #{b}, #{c}); }
    }
}'''
        self.check_sources(main.replace('LOOKUP', lookup), model, expected='true true true\n')

    def test_optional_owners(self):
        text = ADAPTER.read_text()
        start = text.index('for (candidate in callables)', text.index('public static indexedRead'))
        guard = text[start:text.index('let applied =', start)]
        model = '''package probe
class Type { public construct(visible Int id) {} public value() -> Int => id }
class Kind { visible String symbolKind => "array-getter" }
class CallableSignature { visible Kind identity => Kind() public construct(visible Type? ownerType) {} }
'''
        main = '''package probe
class Main {
    public static matches(CallableSignature[] callables, CallableSignature getter) -> Bool {
        GUARD
            return true
        }
        return false
    }
    public static main() {
        let a = CallableSignature(Type(1))
        let b = CallableSignature(Type(2))
        let absent = CallableSignature(null)
        let hit = matches([absent, b, a], a)
        let miss = matches([absent, b], a)
        let none = matches([a], absent)
        external { console.log(#{hit}, #{miss}, #{none}); }
    }
}'''
        self.check_sources(main.replace('GUARD', guard), model, expected='true false false\n')
        for name in ('candidateOwner', 'getterOwner'):
            invalid = guard.replace('!' + name + ' ||', '')
            self.assertNotEqual(invalid, guard)
            self.check_sources(main.replace('GUARD', invalid), model, error="No overload of 'value'")
