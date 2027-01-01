"""Safe reads retain the declaring type arguments through inferred calls."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
PAIR = """package probe
class Pair<Key, Value> { public construct(public Key key, public Value value) {} }
"""
MAIN = """package probe
class Lookup<K, V> {
    public construct(visible Pair<K, V>? entry) {}
    public read(K key) -> V? { return getPair(key)?.value; }
    getPair(K key) => entry
}
class Main { public static main() {
    let hit = Lookup<Bool, Int>(Pair<Bool, Int>(true, 42)).read(true)
    let miss = Lookup<Bool, Int>(null).read(false) == null
    external { console.log(#{hit}, #{miss}); }
} }
"""
INDEX = """package probe
class Lookup<K, V> {
    public construct(visible Pair<K, V>? entry) {}
    this[K key] -> V? { get { return getPair(key)?.value; } }
    getPair(K key) => choose(key)
    choose(K key) => entry
}
class Main { public static main() {
    let hit = Lookup<Bool, Int>(Pair<Bool, Int>(true, 42))[true]
    let miss = Lookup<Bool, Int>(null)[false] == null
    external { console.log(#{hit}, #{miss}); }
} }
"""


class SafeAppliedField(unittest.TestCase):
    def check(self, main, pair=PAIR, error=None, span=(39, 58, 36, 42), line=4, output='42 true\n', extra=(), message=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, model = Path(tmp, 'Main.flat'), Path(tmp, 'Pair.flat')
            src.write_text(main)
            model.write_text(pair)
            files = [src, model]
            for name, contents in extra:
                path = Path(tmp, name)
                path.write_text(contents)
                files.append(path)
            for order in (files, files[::-1]):
                first = order[0]
                with self.subTest(first=first.name, error=error):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                          'probe/Main', '-o', out], cwd=tmp, text=True, capture_output=True, timeout=90)
                    log = run.stdout + run.stderr
                    if not error:
                        self.assertEqual(run.returncode, 0, log[-600:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), output)
                        continue
                    self.assertNotEqual(run.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    if error in ('Invalid interface method', 'Invalid interface method equals', 'Invalid interface method check'):
                        method = 'any' if error == 'Invalid interface method' else error.split()[-1]
                        self.assertEqual(run.returncode, 1)
                        self.assertFalse(out.with_suffix('.js.flat-incremental.json').exists())
                        self.assertFalse(report['cancelled'])
                        self.assertFalse(report['complete'])
                        self.assertEqual(report['records'], [])
                        self.assertEqual(report['diagnosticCount'], 1)
                        self.assertTrue(report['cleanupSettled'])
                        self.assertTrue(report['terminalFailure'].endswith(f": Invalid interface method '{method}'"), report)
                        continue
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(record['code'], error)
                    if message is not None:
                        self.assertEqual(record['message'], message)
                    self.assertEqual(Path(record['source']).resolve(), src.resolve())
                    start, end, i, j = span
                    self.assertEqual(record['range'], dict(startLine=line, endLine=line, startColumn=start,
                                                           endColumn=end, startTokenIndex=i, endTokenIndex=j))

    def test_inherited_endpoint(self):
        model = 'package probe\ntrait Read<E> { visible E head }\n'
        source = '''package probe
abstract class Base<A,B> {
    visible var B? stored
    public var B head { get { return null; } set { stored = value; } }
}
class Child<T> extends Base<Bool,T> implements Read<T> {}
class Main { public static main() {
    let child = Child<Int>()
    let Read<Int> view = child
    let a = child.head
    let b = view.head
    child.head = 7
    let n = child.stored
    external { console.log(#{a}, #{b}, #{n}); }
} }
'''
        middle = source.replace('class Child<T> extends Base<Bool,T>',
                                'abstract class Mid<X,Y> extends Base<Y,X> {}\nclass Child<T> extends Mid<T,Bool>')
        for main, line, token in ((source, 10, 81), (middle, 11, 98)):
            self.check(main, model, output='null null 7\n')
            self.check(main.replace('let a =', 'let Int a ='), model, 'binding.local-initializer-type',
                       (5, 27, token, token + 7), line=line)
            self.check(main.replace('let b =', 'let Int b ='), model, 'binding.local-initializer-type',
                       (5, 26, token + 6, token + 13), line=line + 1)
            self.check(main.replace('head = 7', 'head = null'), model, 'type.call-no-match',
                       (5, 22, token + 12, token + 17), line=line + 2)

    def test_endpoint_observations(self):
        contract = """package probe
trait List<E> { visible E first visible E last }
class Node<E> { public construct(visible E data) {} }
"""
        source = """package probe
class LinkedList<E> implements List<E> {
    visible var Node<E>? start
    visible var Node<E>? current
    visible var Int writes = 0
    public var E first {
        get {
            let node = start
            if (node != null) return node.data
            return null
        }
        set {
            prepend(value)
        }
    }

    public var E last {
        get {
            let node = current
            if (node != null) return node.data
            return null
        }
        set {
            add(value)
        }
    }

    prepend(E value) { start = Node<E>(value); writes++; }
    add(E value) { current = Node<E>(value); writes++; }
}
class Effects {
    visible var Int calls = 0
    public receiver(LinkedList<Int> list) -> LinkedList<Int> { calls++; return list; }
    public value() -> Int { calls++; return 0; }
}
class Main { public static main() {
    let list = LinkedList<Int>()
    let List<Int> view = list
    let a = list.first
    let b = view.last
    let effects = Effects()
    effects.receiver(list).first = effects.value()
    list.last = 2
    let c = view.first
    let d = list.last
    let n = list.writes
    let calls = effects.calls
    external { console.log(#{calls}, #{a}, #{b}, #{c}, #{d}, #{n}); }
} }
"""
        self.check(source, contract, output='2 null null 0 2 2\n')
        for value in ('null', 'true', 'a'):
            self.check(source.replace('list.last = 2', 'list.last = ' + value), contract,
                       'type.call-no-match', (5, 17 + len(value), 244, 249), line=43)
        self.check(source.replace('let a =', 'Int a ='), contract,
                   'binding.local-initializer-type', (5, 23, 212, 218), line=39)
        self.check(source.replace('let b =', 'Int b ='), contract,
                   'binding.local-initializer-type', (5, 22, 218, 224), line=40)

    def test_safe_local_getter_self_host(self):
        binder = (CLI.parents[3] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
                  / 'PrimitiveClassBinder.flat').read_text()
        start = binder.index('                let scope = declarationContext', binder.index('let applied = PrimitiveAppliedProperty.bind'))
        block = binder[start:binder.index('                let properties = constructors.filter', start)]
        model = '''package probe
class UserClassSemanticType { public kind() => "user-class" public value() => 1 visible Int declarationIdentity = 1 }
class Methods { public filter(func(Method item) -> Bool) => this public any(func(Method item) -> Bool) -> Bool => func(Method()) visible Bool isNotEmpty = true }
class Method { visible String name = "read" visible Bool propertyGetter = true visible Bool staticMethod = false }
class Owner { visible String? parentName = "Base" public methodValues() => Methods() }
class PrimitiveResolvedDeclarationContext { public classFor(Int identity) -> Owner? => Owner() }
class Access { visible String memberName = "read" visible Int range = 1 }
class BoundExpression {}
class PrimitiveAppliedProperty { public static canReadPrivate(Int id, Int bound, PrimitiveResolvedDeclarationContext c) => false }
class PrimitiveStringAdapter { public static call(String name, Methods methods, Int owner, BoundExpression[] args, PrimitiveResolvedDeclarationContext c, Int constructors, PrimitiveResolvedDeclarationContext hierarchy, Bool safeAccess, Int callRange) => 42 }
'''
        source = '''package probe
class Main {
    var PrimitiveResolvedDeclarationContext? declarationContext = PrimitiveResolvedDeclarationContext()
    var PrimitiveResolvedDeclarationContext? typeHierarchy = PrimitiveResolvedDeclarationContext()
    var Int boundType
    var Int constructors
    propertyCandidates(String name) => Methods()
    matchesOwner(Method item, Int id) => true
    publicGetter(Method item, UserClassSemanticType concrete, PrimitiveResolvedDeclarationContext c) => true
    memberFailure(Access a, String code, String message) => message
    inheritedRead(Owner o, String name, Int owner, Int range, PrimitiveResolvedDeclarationContext scope, PrimitiveResolvedDeclarationContext hierarchy, Access a) -> Int? => null
    public run(Access access, UserClassSemanticType ownerType, Int owner) -> Int {
''' + block + '''        return 0
    }
    public static main() { let n = Main().run(Access(), UserClassSemanticType(), 1); external { console.log(#{n}); } }
}
'''
        self.check(source, model, output='42\n')

    def test_safe_inherited_cursor(self):
        contract = '''package probe
trait Cursor<E> { visible E stepNext visible E current => null }
'''
        source = '''package probe
abstract class Base<A,B> {
    public construct(visible B payload) {}
    visible B stepNext => payload
}
abstract class Middle extends Base<Bool,Int> { public construct() => super(9) }
class Empty extends Middle implements Cursor<Int> { public construct() => super() }
class Main {
    public static observe(Empty? value) -> Empty? { external { console.log('read'); } return value }
    public static main() {
        let Cursor<Int>? cursor = Empty()
        let Cursor<Int>? missing = null
        let Int? hit = observe(Empty())?.stepNext
        let absent = observe(null)?.stepNext == null
        let Int? via = cursor?.stepNext
        let miss = missing?.stepNext == null
        let fallback = cursor?.current == null
        external { console.log(#{hit}, #{absent}, #{via}, #{miss}, #{fallback}); }
    }
}
'''
        getter = 'visible B stepNext => payload'
        expected = 'read\nread\n9 true 9 true true\n'
        self.check(source, contract, output=expected)
        self.check(source.replace(getter, 'public B stepNext <=> payload'), contract, output=expected)
        self.check(source.replace(getter, '').replace('visible B payload', 'visible B stepNext'),
                   contract, output=expected)
        self.check(source.replace(getter, "visible B stepNext { get { external { console.log('get'); } return payload; } }"),
                   contract, output='read\nget\nread\nget\n9 true 9 true true\n')
        shadow = source.replace('super(9) }', 'super(9)\n    override visible Int stepNext => 12\n}')
        self.check(shadow, contract, output='read\nread\n12 true 12 true true\n')

    def test_safe_inherited_visibility_and_type(self):
        source = """package probe
abstract class Base<A,B> {
    public construct(visible B payload) {}
    visible B stepNext => payload
}
abstract class Middle extends Base<Bool,Int> { public construct() => super(9) }
class Empty extends Middle { public construct() => super() }
class Main { public static main() {
    let Empty? x = Empty()
    let Int? hit = x?.stepNext
    external { console.log(#{hit}); }
} }
"""
        getter = 'visible B stepNext => payload'
        self.check(source.replace('super() }', 'super()\n    override visible Int stepNext => 21\n}'),
                   output='21\n')
        self.check(source.replace(getter, 'visible B? stepNext => null'), output='null\n')
        self.check(source.replace(getter, 'private B stepNext => payload'),
                   error='binding.inaccessible-member', span=(20, 31, 83, 86), line=10)
        self.check(source.replace(getter, '').replace('visible B payload', 'private B stepNext'),
                   error='binding.inaccessible-field', span=(20, 31, 78, 81), line=10)
        self.check(source.replace('Int? hit', 'Bool? hit'),
                   error='binding.local-initializer-type', span=(5, 32, 78, 86), line=10)
        self.check(source.replace('Int? hit', 'Int hit'),
                   error='binding.local-initializer-type', span=(5, 30, 78, 85), line=10)

    def test_required_cursor_not_widened_by_override_stub(self):
        source = """package probe
class Base<In,Out> implements Cursor<Out> { override visible Out stepNext => null }
class Main { public static advance(Cursor<Int> input) -> Int { return input.stepNext; }
public static main() {} }
"""
        self.check(source, 'package probe\ntrait Cursor<E> { visible E stepNext }\n', output='')

    def test_while_cursor(self):
        node = """package probe
class Node<E> { public construct(visible E data, visible Node<E>? next) {} }
"""
        source = """package probe
class Walk<E> {
    public construct(visible var Node<E>? start) {}
    touch() {}
    public read() -> Int {
        var Node<E>? cur = start
        while (cur != null) {
            let next = cur.next
            return 42
        }
        return 0
    }
}
class Main { public static main() {
    let hit = Walk<Int>(Node<Int>(0, null)).read()
    let miss = Walk<Int>(null).read()
    external { console.log(#{hit}, #{miss}); }
} }
"""
        stable = source.replace('var Node<E>? cur', 'let cur')
        for case in (source, stable, stable.replace('let next', 'touch(); let next'),
                     source.replace('let next = cur.next', 'let item = cur; touch(); let next = item.next')):
            self.check(case, node, output='42 0\n')
        advance = source.replace('while (cur', 'var Int count = 0\n        while (cur').replace(
            'return 42', 'count++; cur = next').replace('return 0', 'return count').replace(
            'Node<Int>(0, null)', 'Node<Int>(0, Node<Int>(1, null))')
        self.check(advance, node, output='2 0\n')
        for case, line, span in [
            (source.replace('let next', 'touch(); let next'), 8, (33, 41, 57, 60)),
            (source.replace('let next', 'cur = null; let next'), 8, (36, 44, 57, 60)),
            (source.replace('return 42', 'let item = cur.data; return 42'), 9, (24, 32, 59, 62)),
            (source.replace('return 0', 'let after = cur.next; return 0'), 11, (21, 29, 62, 65)),
            (source.replace('cur !=', 'start !=').replace('cur.next', 'start.next'), 8, (24, 34, 53, 56)),
            (source.replace('let next = cur.next', 'let alias = start; let next = alias.next'), 8, (43, 53, 58, 61)),
            (source.replace('cur != null', 'true'), 8, (24, 32, 51, 54)),
            (source.replace('cur != null', 'cur != null && effect()').replace(
                'touch() {}', 'effect() -> Bool => true'), 8, (24, 32, 59, 62)),
        ]:
            self.check(case, node, 'binding.unresolved-member', span, line=line)

    def test_receiver(self):
        self.check(MAIN.replace('getPair(key)?.value', 'entry?.value'))
        self.check(MAIN.replace('getPair(K key) =>', 'getPair(K key) -> Pair<K, V>? =>'))
        self.check(MAIN)

    def test_indexer(self):
        self.check(INDEX)

    def test_contract(self):
        self.check(MAIN.replace('-> V?', '-> V'), error='type.return', span=(38, 57, 35, 41))
        self.check(MAIN.replace('-> V?', '-> K?'), error='type.return')
        self.check(MAIN, PAIR.replace('public Value', 'private Value'), 'binding.inaccessible-field')

    def test_arrow_getters(self):
        getter = PAIR.replace('public Value value) {}', 'public Value stored) {}\n public Value value => stored\n')
        self.check(MAIN, getter)
        self.check(MAIN, getter.replace('public Value value', 'private Value value'), 'binding.inaccessible-member')
        self.check(MAIN, getter.replace('=> stored', '=> stored\n public Value value => stored'),
                   'binding.ambiguous-member')

    def test_indexer_getter_visibility(self):
        getter = PAIR.replace('public Value value) {}', 'public Value stored) {}\n public Value value => stored\n')
        self.check(INDEX, getter)
        self.check(INDEX, getter.replace('public Value value', 'private Value value'),
                   'binding.inaccessible-member', (38, 57, 37, 43))

    def test_safe_getter_candidates(self):
        model = PAIR.replace('public Value value) {}', 'public Value stored, public Value other) {}\n BODY\n')
        main = MAIN.replace('true, 42', 'true, 42, 13')
        getter = 'public Value value => stored'
        for other in ('private Value value => other', 'public static Int value => 9',
                      'public value() -> Value => other'):
            for members in ((getter, other), (other, getter)):
                self.check(main, model.replace('BODY', '\n '.join(members)))
        self.check(main, model.replace('BODY', 'public value() -> Value => other'), 'binding.unresolved-member')
        self.check(main, model.replace('BODY', 'private value() -> Value => stored'), 'binding.inaccessible-member')
        self.check(main, model.replace('BODY', 'public static Int value => 9'), 'type.call-no-match')

    def test_applied_trait_default(self):
        model = """package probe
class Pair<A,B> { public construct(public A key, public B value) {} }
trait Items<T> { public filter(func(T x, Int i, Items<T> list) -> Bool) -> Int { return 1; } }
"""
        main = """package probe
class Table<K,V> implements Items<Pair<K,V>> {
    visible Int entries => filter({ true })
    public construct() {}
    override public filter(func(Pair<K,V> x, Int i, Table<K,V> map) -> Bool) -> Int { return 42; }
}
class Main { public static main() {
    let hit = Table<Bool,Int>().entries
    external { console.log(#{hit}); }
} }
"""
        self.check(main, model, output='42\n')
        for expr in ('1', 'null'):
            self.check(main.replace('true', expr), model, 'type.callback-return',
                       (37, 37 + len(expr), 27, 28), line=3)

    def test_scoped_trait_callback(self):
        model = """package probe
class Pair<K,V> { public construct(public K key, public V value) {} }
trait Items<T> { public forEach(func(T x, Int i, Items<T> list)) => this { } }
"""
        main = """package probe
class Table<K,V> implements Items<Pair<K,V>> {
    visible var Int count = 0
    public construct() {}
    public construct(visible var Pair<K,V> item) {}
    override public forEach(func(Pair<K,V> x, Int i, Table<K,V> map)) => this { func(item, 1, this) }
    public add(K key, V value) -> V { count++; item = Pair<K,V>(key, value); return value; }
    public add(Pair<K,V> pair) { count++ }
    public mapValues<Out>(func(Pair<K,V> x, Int i, Table<K,V> map) -> Out) -> Table<K,Out> {
        let map = Table<K,Out>()
        forEach({ map.add(_x.key, func(_x, _i, this)) })
        return map
    }
}
class Main { public static apply(Table<Bool,Int> src, f(Pair<Bool,Int> x, Int i, Table<Bool,Int> map) -> Int) -> Int { return src.mapValues(f).item.value; } public static main() {
    let source = Table<Bool,Int>(Pair<Bool,Int>(true, 41))
    let n = apply(source, { _x.value + _i })
    external { console.log(#{n}); }
} }
"""
        self.check(main, model, output='42\n')
        self.check(main.replace('_x.value + _i', '_x.key'), model, 'type.callback-return',
                   (29, 35, 299, 302), line=17)
        self.check(main.replace('_x.value + _i', 'null'), model, 'type.callback-return',
                   (29, 33, 299, 300), line=17)

    def test_trait_null_fallback(self):
        model = """package probe
class Pair<K,V> { public construct(public K key, public V value) {} }
trait Items<T> {
    public firstWhere(func(T x, Int i, Items<T> list) -> Bool) -> T => null { }
}
"""
        main = """package probe
class Table<K,V> implements Items<Pair<K,V>> {
    public construct(public Pair<K,V> pair) {}
    override public firstWhere(func(Pair<K,V> x, Int i, Table<K,V> map) -> Bool) -> Pair<K,V> => null {
        if (func(pair, 0, this)) return pair
    }
}
class Main {
    public static read(Items<Pair<Bool,Int>> source, Bool yes) -> Pair<Bool,Int>? { return source.firstWhere({ yes }); }
    public static main() {
        let table = Table<Bool,Int>(Pair<Bool,Int>(true,42))
        let hit = read(table, true)?.value
        let miss = read(table, false) == null
        external { console.log(#{hit}, #{miss}); }
    }
}
"""
        self.check(main, model)
        self.check(main.replace('Int>? { return source', 'Int> { return source'), model,
                   'type.return', (91, 117, 117, 125), line=9)
        self.check(main.replace('{ yes }', '{ 1 }'), model,
                   'type.call-no-match', (92, 116, 118, 126), line=9)
        generic = """package probe
class Bag<E> implements Items<E> {
    public construct(public E item) {}
    override public firstWhere(func(E x, Int i, Bag<E> bag) -> Bool) -> E => null {
        if (func(item, 0, this)) return item
    }
}
class Main {
    public static main() {
        let bag = Bag<Int>(42)
        let hit = bag.firstWhere({ true })
        let miss = bag.firstWhere({ false }) == null
        external { console.log(#{hit}, #{miss}); }
    }
}
"""
        self.check(generic, model)

    def test_runtime_class_location(self):
        model = '''package probe
class Parent {
    public label() -> String => "#{class.location} #{this.class.location}"
}
'''
        main = '''package probe
class Child extends Parent {}
class Main { public static main() {
    let label = Child().label()
    external { console.log(#{label}); }
} }
'''
        self.check(main, model, output='probe/Child probe/Child\n')
        self.check(main, model.replace('"#{class.location} #{this.class.location}"', 'this.class.location'),
                   output='probe/Child\n')
        self.check(main.replace('Child().label()', 'Child().label(Pair<Int, Int>(1, 42))').replace(
            'class Child extends Parent {}',
            'class Child { public label(Pair<Int, Int> class) -> Int { return class.location; } }'), PAIR.replace("Value value", "Value location"), output='42\n')
        static = '''package probe
class Main {
    public static label() -> String { return class.location; }
    public static main() {}
}
'''
        self.check(static, error='binding.unresolved-reference', line=3, span=(46, 51, 14, 15))
        self.check(static.replace('static label', 'label').replace('class.location', 'missing.location'),
                   error='binding.unresolved-reference', line=3, span=(39, 46, 13, 14))
        self.check(static.replace('static label() -> String', 'label() -> Int'),
                   error='type.return', line=3, span=(36, 50, 13, 16))

    def test_mixed_trait_storage(self):
        contract = '''package probe
trait Slots<E> { visible E first }
trait L implements Slots<Entry> {}
trait R implements Slots<Entry> {}
'''
        main = '''package probe
class Entry {}
class Empty implements L, R {}
class Zero implements Slots<Int> {}
class Main {
    public static miss(Slots<Entry> x) -> Entry? { return x.first; }
    public static read(Slots<Int> x) -> Int { return x.first; }
    public static main() {
        let a = miss(Empty()) == null
        let b = read(Zero())
        external { console.log(#{a}, #{b}); }
    }
}
'''
        for parents in ('L, R', 'R, L', 'Slots<Entry>'):
            self.check(main.replace('L, R', parents), contract, output='true 0\n')
        self.check(main.replace('Entry?', 'Entry'), contract, 'type.return', line=6, span=(58, 65, 40, 43))

    def test_trait_read_collisions(self):
        contract = '''package probe
trait Slots<E> { visible E first visible var Int count }
'''
        main = '''package probe
class Parent { public first() -> Int => 99 }
class C extends Parent implements Slots<Int> {
    visible Int first = 17
    public first(Int n) -> Int => n
    public bump() { count++; }
}
class Main {
    public static read(Slots<Int> x) -> Int { return x.first; }
    public static current(Slots<Int> x) -> Int { return x.count; }
    public static other(Parent x) -> Int { return x.first(); }
    public static main() {
        let x = C()
        x.bump()
        let a = read(x)
        let b = current(x)
        let c = other(x)
        let d = x.first(42)
        external { console.log(#{a}, #{b}, #{c}, #{d}); }
    }
}
'''
        self.check(main, contract, output='17 1 99 42\n')
        self.check(main.replace('visible Int first = 17', 'public first() -> Int => 23\n    visible Int first = 17'),
                   contract, output='17 1 23 42\n')

        self.check(main.replace('visible Int first = 17', 'visible Int first => 17'),
                   contract, output='17 1 17 42\n')

    def test_trait_getter_only(self):
        contract = 'package probe\ntrait Slots<E> { visible E first }\n'
        main = """package probe
class Entry { visible Int n = 42 }
class Empty implements Slots<Bool> {}
class C implements Slots<Entry> { visible Entry first => Entry() }
class Main {
    public static read(Slots<Entry> x) -> Entry { return x.first; }
    public static main() {
        let n = read(C()).n
        external { console.log(#{n}); }
    }
}
"""
        self.check(main, contract, output='42\n')
        self.check(main.replace('visible Entry first', 'private Entry first'), contract,
                   'type.interface-visibility', line=4, span=(1, 67, 20, 36))
        self.check(main.replace('visible Entry first => Entry()', 'private Entry first = Entry()'), contract,
                   'type.interface-visibility', line=4, span=(1, 66, 20, 36))

    def test_trait_read(self):
        for edge, declaration, span in (('T', 'T { visible Entry first }', (56, 63, 26, 29)),
                                        ('T<Entry>', 'T<E> { visible E first }', (63, 70, 32, 35))):
            contract = 'package probe\ntrait ' + declaration + '\n'
            required = '''package probe
class Entry {}
class C implements EDGE {}
class Main { public static read(EDGE x) -> Entry { return x.first; }
public static main() { let v = read(C()) }
}
'''.replace('EDGE', edge)
            self.check(required, contract, 'type.return', span)
            source = '''package probe
class Entry { public construct(visible Int value) {} }
class Empty implements EDGE {}
class Stored implements EDGE { public construct(visible Entry first) {} }
class Computed implements EDGE {
    visible var Int calls = 0
    visible Entry first => getEntry()
    public getEntry() -> Entry { calls++; return Entry(42); }
}
class Reader {
    visible var Int calls = 0
    public once(EDGE x) -> EDGE { calls++; return x; }
    public read(EDGE x) -> Entry? { return once(x).first; }
}
class Main { public static main() {
    let r = Reader()
    let computed = Computed()
    let empty = r.read(Empty()) == null
    let stored = r.read(Stored(Entry(17)))?.value
    let hit = r.read(computed)?.value
    external { console.log(#{empty}, #{stored}, #{hit}, #{r.calls}, #{computed.calls}); }
} }
'''.replace('EDGE', edge)
            self.check(source, contract, output='true 17 42 3 1\n')

    def test_trait_storage_interpolation(self):
        contract = '''package probe
trait Items<E> {
    visible E first
    public show(Int first) -> String => "#first"
    public toEnglish() -> String => "#first"
}
'''
        source = '''package probe
class Pair<K,V> { public construct(public K key, public V value) {} }
class Bag<K,V> implements Items<Pair<K,V>> {}
class Main { public static main() {
    let b = Bag<Bool,Int>()
    let text = b.toEnglish()
    let shadow = b.show(77)
    external { console.log(#{text}, #{shadow}); }
} }
'''
        self.check(source, contract, output='null 77\n')
        self.check(source, contract.replace('visible E first', 'visible E? first'), output='null 77\n')
        getter = source.replace('Items<Pair<K,V>> {}', '''Items<Int> { visible var Int calls = 0
    visible Int first => read()
    public read() -> Int { calls++; return 42; } }''').replace('#{shadow}', '#{shadow}, #{b.calls}')
        self.check(getter, contract, output='42 77 1\n')
        self.check(source.replace('Items<Pair<K,V>> {}', 'Items<Pair<K,V>> { public bad() -> Pair<K,V> { return first; } }'),
                   contract, error='type.return', line=3, span=(81, 86, 55, 56))
        self.check(source.replace('Items<Pair<K,V>> {}', 'Items<Pair<K,V>>, Other {}'),
                   contract + 'trait Other { visible Int first }\n', error='binding.ambiguous-member',
                   line=3, span=(1, 53, 24, 45))

    def test_trait_storage_types(self):
        contract = '''package probe
trait Slots<E> { visible E first visible UShort second visible Int count visible Bool flag }
'''
        main = '''package probe
class UByte {}
class UShort {}
class C implements Slots<UByte> {}
class Main { public static main() {
    let x = C()
    external { console.log(#{x.first}, #{x.second}, #{x.count}, #{x.flag}); }
} }
'''
        self.check(main, contract, output='null null 0 false\n')
        self.check(main.replace('Slots<UByte> {}', 'Slots<UByte> { public bad() -> UByte { return first; } }'),
                   contract, error='type.return', line=4, span=(66, 71, 26, 27))

    def test_trait_storage_diamond(self):
        contract = '''package probe
trait Base<E> { visible E first }
trait L implements Base<Entry> {}
trait R implements Base<Entry> {}
'''
        main = '''package probe
class Entry {}
class C implements L, R {}
class Main { public static main() {
    let v = C().first
    external { console.log(#{v}); }
} }
'''
        self.check(main, contract, output='null\n')
        conflict = contract.replace('R implements Base<Entry>', 'R implements Base<Entry?>')
        for parents in ('L, R', 'R, L'):
            self.check(main.replace('L, R', parents), conflict, error='binding.ambiguous-member',
                       line=3, span=(1, 27, 6, 14))

    def test_trait_storage_overloads(self):
        contract = '''package probe
trait Slots { visible var Int first visible Int second }
trait Other { public first(Int i) -> Int => i }
'''
        main = '''package probe
class C implements Slots, Other { public second(Int i) -> Int => i }
class Main { public static main() {
    let x = C()
    let a = x.first(7)
    let b = x.second(9)
    external { console.log(#{x.first}, #{x.second}, #{a}, #{b}); }
} }
'''
        for parents in ('Slots, Other', 'Other, Slots'):
            self.check(main.replace('Slots, Other', parents), contract, output='0 0 7 9\n')

    def test_trait_storage_application_identity(self):
        base = 'package common\nimport left/Array\ntrait Base<E> { visible E first }\n'
        main = '''package probe
import a/L
import b/R
import left/Array
class C implements L, R {}
class Main { public static main() {
    let v = C().first
    external { console.log(#{v}); }
} }
'''
        models = [('Entry.flat', 'package left\nclass Entry {}\n'),
                  ('Right.flat', 'package right\nclass Entry {}\n'),
                  ('Array.flat', 'package left\nclass Array<E> {}\n')]
        left = 'package a\nimport common/Base\nimport left/Entry\nimport left/Array\ntrait L implements Base<Entry> {}\n'
        right = 'package b\nimport common/Base\nimport left\ntrait R implements Base<Entry> {}\n'
        for parents in ('L, R', 'R, L'):
            source = main.replace('L, R', parents)
            self.check(source, base, output='null\n', extra=models + [('L.flat', left), ('R.flat', right)])
            self.check(source, base, output='null\n', extra=models + [
                ('L.flat', left.replace('Base<Entry>', 'Base<Entry[]>')),
                ('R.flat', right.replace('Base<Entry>', 'Base<Array<Entry>>'))])
            self.check(source, base, error='binding.ambiguous-member', message="Ambiguous trait storage 'first'",
                       line=5, span=(1, 27, 14, 22), extra=models + [
                           ('L.flat', left), ('R.flat', right.replace('import left', 'import right/Entry'))])

    def test_optional_read_required_write(self):
        source = '''package probe
class Lookup<K, V> {
    var Pair<K, V>? entry
    this[K key] -> V? {
        get { return key ? getPair(key)?.value : null }
        set(V next) { entry = Pair<K, V>(key, next) }
    }
    getPair(K key) => entry
}
class Main { public static main() {
    let table = Lookup<Bool, Int>()
    let miss = table[true] == null
    let Int stored = table[true] = 42
    let Int? hit = table[true]
    external { console.log(#{hit}, #{miss}, #{stored}); }
} }
'''
        self.check(source, output='42 true 42\n')
        self.check(source.replace('-> V?', '-> V'), error='type.return', line=5, span=(22, 54, 30, 40))
        self.check(source.replace('Int? hit', 'Int hit'), error='binding.local-initializer-type',
                   line=14, span=(5, 30, 110, 118))
        self.check(source.replace('key, next)', 'key, value)'), error='binding.unresolved-reference',
                   line=6, span=(47, 52, 59, 60))

    def test_structural_setter(self):
        source = '''package probe
class Table {
    visible var Int result = 0
    this[Int i] -> Int {
        get { return result; }
        set(INPUT next) { result = READ; }
    }
}
class Main { public static main() {
    let t = Table()
    t[0] = VALUE
    let hit = t[0]
    external { console.log(#{hit}); }
} }
'''
        nested = source.replace('INPUT', 'Pair<Int, Pair<Int, Int>>').replace('READ', 'next.value.value')
        self.check(nested.replace('VALUE', 'Pair<Int, Pair<Int, Int>>(1, Pair<Int, Int>(2, 42))'), output='42\n')
        nullable = source.replace('READ', 'next == null ? 42 : 0').replace('VALUE', 'null')
        self.check(nullable.replace('INPUT', 'Outer.Child?'), 'package probe\nclass Outer { class Child {} }\n',
                   output='42\n')
        self.check(nullable.replace('INPUT', 'Int[]?'), output='42\n')

    def test_invalid_setter(self):
        source = ('package probe\nclass C { this[Int i] -> Int {\nHEADER\n} }\n'
                  'class Main { public static main() {} }\n')
        for header, span in [('get {} get {}', (8, 11, 16, 17)),
                             ('set {} set(Int next) {}', (8, 11, 16, 17)),
                             ('set(Int i) {}', (9, 10, 16, 17))]:
            self.check(source.replace('HEADER', header), error='invalid-class-syntax', line=3, span=span)
        for header, span in [('set(Int a, Int b) {}', (1, 20, 13, 22)),
                             ('set(Box<> next) {}', (1, 18, 13, 21)),
                             ('set() {}', (1, 8, 13, 17)),
                             ('set(Int) {}', (1, 11, 13, 18))]:
            self.check(source.replace('HEADER', header), error='invalid-braced-member', line=3, span=span)

    def test_applied_callback_self(self):
        model = PAIR + '''
trait Items<T> {
    public any(anyFunc(T x, Int i, Items<T> list) -> Bool) => false { return false }
}
'''
        source = '''package probe
class Parent {}
class Table<K,V> extends Parent implements Items<Pair<K,V>> {
    public construct(visible Pair<K,V> item) {}
    override public any(func(Pair<K,V> x, Int i, Table<K,V> map) -> Bool) => false {
        return func(item, 1, this)
    }
}
class Main { public static main() {
    let table = Table<Bool,Int>(Pair<Bool,Int>(true, 41))
    let found = table.any({ _x.value + _i == 42 })
    external { console.log(#{found}); }
} }
'''
        self.check(source, model, output='true\n')
        # Keep the body independent of the mismatched slot so validation,
        # rather than invocation of the callback, has to reject the override.
        unused = source.replace('return func(item, 1, this)', 'return false').replace(
            'table.any({ _x.value + _i == 42 })', 'false')
        for wrong in ('Table<V,K> map', 'Table<K,K> map'):
            self.check(unused.replace('Table<K,V> map', wrong), model, 'Invalid interface method')
        self.check(unused.replace('Int i', 'Bool i'), model, 'Invalid interface method')

    def test_bucket_iterator_assignment(self):
        model = PAIR + '''
trait Cursor<E> { visible E stepNext }
'''
        source = '''package probe
class Concrete<E> implements Cursor<E> {
    public construct(visible E item) {}
    visible E stepNext => item
}
class Bucket<E> {
    public construct(visible E item) {}
    visible Concrete<E> iterator => Concrete<E>(item)
}
class Walk<K,V> {
    var Cursor<Pair<K,V>> valueIterator
    public construct(visible Cursor<Bucket<Pair<K,V>>> bucketIterator) {}
    public read() -> V {
        valueIterator = bucketIterator.stepNext.iterator
        return valueIterator.stepNext.value
    }
}
class Main { public static main() {
    let item = Pair<Bool,Int>(true,42)
    let buckets = Concrete<Bucket<Pair<Bool,Int>>>(Bucket<Pair<Bool,Int>>(item))
    let result = Walk<Bool,Int>(buckets).read()
    external { console.log(#{result}); }
} }
'''
        self.check(source, model, output='42\n')
        self.check(source.replace('valueIterator =', 'this.valueIterator ='), model, output='42\n')
        self.check(source.replace('var Cursor<Pair<K,V>>', 'var Cursor<Pair<V,K>>'), model,
                   'binding.field-assignment-type', (25, 57, 106, 111), line=14)
        self.check(source.replace('visible Concrete<E> iterator', 'visible Concrete<E>? iterator'), model,
                   'binding.field-assignment-type', (25, 57, 107, 112), line=14)

    def test_applied_owner_overload(self):
        model = '''package probe
trait Items<T> { public equals(Object? another) -> Bool }
'''
        source = '''package probe
class Parent { public equals(Object? another) => false }
class Table<K,V> extends Parent implements Items<Int> {
    override public equals(Object? other) => other != null
    public equals(Table other) => false
    public pick(Object? other) => 1
    public pick(Table other) => 2
    public pick(Int other) => 3
}
class Main { public static main() {
    let a = Table<Bool,Int>()
    let b = Table<Bool,Int>()
    let Object boxed = a
    let Object? absent = null
    let broad = a.equals(boxed)
    let missing = a.equals(absent)
    let same = a.equals(a)
    let separate = a.equals(b)
    let cast = a.equals((Table)boxed)
    let different = a.pick(Table<Int,Bool>())
    let typed = a.pick(b)
    let scalar = a.pick(42)
    external { console.log(#{broad}, #{missing}, #{same}, #{separate}, #{cast}, #{different}, #{typed}, #{scalar}); }
} }
'''
        self.check(source, model, output='true false false false false 1 2 3\n')

        strict = source.split('    let broad')[0].replace('    public pick(Object? other) => 1\n', '')
        for argument in ('Table<Int,Bool>()', 'boxed', 'absent'):
            with self.subTest(argument=argument):
                self.check(strict + f'    let invalid = a.pick({argument})\n}} }}\n', model,
                           'type.call-no-match', span=(19, 20, 112, 113), line=14)

    def test_nullable_contract_and_self_overload(self):
        model = '''package probe
trait Items<T> { public equals(Object? another) => true { return false } }
'''
        source = '''package probe
class Parent { public equals(Object? another) => false }
class Table<K,V> extends Parent implements Items<K> {
    override public equals(Object? other) => true
    public equals(Table other) => false
}
class Main { public static main() {
    let table = Table<Bool,Int>()
    let Object boxed = table
    let generic = table.equals(boxed)
    let typed = table.equals((Table)boxed)
    external { console.log(#{generic}, #{typed}); }
} }
'''
        self.check(source, model, output='true false\n')
        direct = source.replace('Table<K,V>', 'Table').replace('Items<K>', 'Items<Int>')
        self.check(direct.replace('Table<Bool,Int>()', 'Table()').replace('(Table)boxed', 'table'),
                   model, output='true false\n')
        unused = source.split('class Main')[0] + 'class Main { public static main() {} }\n'
        for bad in (unused.replace('Object? other', 'Object other'),
                    unused.replace('Table other', 'Int other'),
                    unused.replace('Table other', 'Parent other'),
                    unused.replace('equals(Table other) => false', 'equals(Table other) => 1')):
            self.check(bad, model, 'Invalid interface method equals')
        self.check(unused.replace('Object?', 'Parent?'), model.replace('Object?', 'Parent?'),
                   'Invalid interface method equals')
        missing = unused.replace('    override public equals(Object? other) => true\n', '')
        self.check(missing, model.replace('=> true { return false }', '-> Bool'),
                   'Invalid interface method equals')

    def test_callback_identity_guard_self_host(self):
        binder = (CLI.parents[3] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
                  / 'PrimitiveInheritanceBinder.flat').read_text()
        method = binder[binder.index('    sameSelfCallback('):binder.index('    sameParameters(')]
        model = '''package probe
class SemanticType { public kind() => "function"
 public value() => 1 }
class FunctionSemanticType extends SemanticType {
 public construct(visible SemanticType returnType, visible Bool asyncFunction) {}
 public parameterTypes() -> SemanticType[] => [returnType]
}
'''
        source = 'package probe\nclass Probe {\n    public ' + method.strip() + '''
}
class Main { public static main() {
 let t = SemanticType()
 let f = FunctionSemanticType(t,false)
 let ok = Probe().sameSelfCallback(f,f,t,t)
 let miss = Probe().sameSelfCallback(f,f,null,t)
 let absent = Probe().sameSelfCallback(f,f,t,null)
 external { console.log(#{ok}, #{miss}, #{absent}); }
} }
'''
        self.check(source, model, output='true false false\n')

    def test_self_overload_requires_inheritable_match(self):
        model = '''package probe
trait Items<T> { public check(Object? another) -> Bool }
'''
        parent = 'class Parent { public check(Object? another) => false }'
        sibling = 'override public check(Object? other) => other != null'
        overload = 'public check(Table other) => false'
        main = '''class Main { public static main() {
    let a = Table()
    let Object boxed = a
    let Object? absent = null
    let x = a.check(boxed)
    let y = a.check(absent)
    let z = a.check(a)
    external { console.log(#{x}, #{y}, #{z}); }
} }
'''
        for first, second in ((sibling, overload), (overload, sibling)):
            source = f'''package probe
{parent}
class Table extends Parent implements Items<Int> {{
    {first}
    {second}
}}
'''
            self.check(source + main, model, output='true false false\n')
            self.check((source + main).replace('check', 'equals'), model.replace('check', 'equals'),
                       output='true false false\n')
            unused = source + 'class Main { public static main() {} }\n'
            for bad in (unused.replace(overload, 'override ' + overload),
                        unused.replace(parent, parent.replace('public', 'private')),
                        unused.replace(parent, parent.replace('public', 'private')[:-1] +
                                       '\n public check(Int other) => true }'),
                        unused.replace(parent, parent.replace('Object?', 'Int'))):
                self.check(bad, model, 'Invalid interface method check')
            matching = parent[:-1] + '\n ' + overload + ' }'
            self.check(source.replace(parent, matching).replace('    ' + overload, '    override ' + overload)
                       + main, model, output='true false false\n')

    def test_self_overload_uses_declaring_ancestor(self):
        model = "package probe\ntrait Items<T> { public check(Object? other) -> Bool }\n"
        ancestor = 'class Ancestor { public check(Object? another) => false }'
        parent = 'class Parent extends Ancestor {}'
        child = """class Table extends Parent implements Items<Int> {
    override public check(Object? other) => other != null
    public check(Table other) => false
}
class Main { public static main() {
    let a = Table()
    let Object boxed = a
    let Object? absent = null
    let x = a.check(boxed)
    let y = a.check(absent)
    let z = a.check(a)
    external { console.log(#{x}, #{y}, #{z}); }
} }
"""
        def program(base, middle):
            return f'package probe\n{base}\n{middle}\n{child}'

        unrelated = parent.replace('{}', '{ public check(Int n) => false }')
        for middle in (parent, unrelated, parent.replace('{}', '{ override public check(Object? n) => false }')):
            self.check(program(ancestor, middle), model, output='true false false\n')
        self.check(program('', unrelated), model + ancestor + '\n', output='true false false\n')
        for bad in (program(ancestor.replace('public', 'private'), parent),
                    program(ancestor.replace('public', 'private'), unrelated),
                    program(ancestor, 'class Parent {}'),
                    program(ancestor, parent.replace('{}', '{ private check(Object? n) => false }')),
                    program(ancestor.replace('public', 'async public'), parent),
                    program(ancestor, parent).replace('public check(Table', 'override public check(Table')):
            self.check(bad, model, 'Invalid interface method check')

        explicit = program(ancestor, parent).replace('public check(Table', 'override public check(Table')
        for visibility in ('public', 'private'):
            inherited = ancestor[:-1] + f'\n {visibility} check(Table other) => true }}'
            self.check(explicit.replace(ancestor, inherited), model,
                       None if visibility == 'public' else 'Invalid interface method check', output='true false false\n')

        root = 'package flat\n' + ancestor.replace('Ancestor', 'Object') + '\n'
        source = model + 'class Parent {}\n' + child
        self.check(source, root, output='true false false\n')
        self.check(source.replace('check', 'equals'), root.replace('check', 'equals'), output='true false false\n')
        self.check(source, root.replace('public', 'private'), 'Invalid interface method check')
        self.check(source, root.replace('package flat', 'package probe'), 'Invalid interface method check')

    def test_ancestor_owner_guards_self_host(self):
        primitive = CLI.parents[3] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
        binder = (primitive / 'PrimitiveInheritanceBinder.flat').read_text()
        partition = (primitive / 'PrimitiveClassPartitionBinder.flat').read_text()
        walk = binder[binder.index('        var PrimitiveInheritanceOwner? current'):
                      binder.index('            for (candidate in owner.unit')]
        start = partition.index('                    var PrimitiveInheritanceOwner? parentOwner')
        local = partition[start:partition.index('                    try {', start)]
        select = partition[partition.index('                        if (parentIdentity) {', start):
                           partition.index('                            let parentSyntax = scope.classFor', start)]
        argument = partition[partition.index('                                ancestors:', start):
                             partition.index('                                parentContext:', start)].rstrip().rstrip(',')
        model = """package probe
class PrimitiveInheritanceOwner { public construct(visible BoundTypeUnit unit, visible Syntax syntax, visible PrimitiveInheritanceOwner? parent = null) {} }
class Syntax { public construct(visible String name) {} }
class BoundTypeUnit { public construct(visible Int identity) {} }
class Scope { public qualifiedName(Int identity) => "flat/Object" }
class Identity { public construct(visible String value) {} }
class Keys { public indexOf(String key) -> Int { if (key == "A") return 0; return 1 } }
"""
        source = """package probe
class Probe {
 public count(PrimitiveInheritanceOwner? ancestors, Scope? childContext) -> Int {
 let origins = Syntax[]
""" + walk + """        }
 return origins.count
 }
 public read(PrimitiveInheritanceOwner? ancestors) -> Bool => ancestors != null
 public check(PrimitiveInheritanceOwner[] owners, Keys completed, Identity parentIdentity) -> Bool {
""" + local + """ for (unit in owners) {
""" + select + """                            return read(
""" + argument + """
                            )
                        }
 }
 return false
 }
}
class Main { public static main() {
 let a = PrimitiveInheritanceOwner(BoundTypeUnit(1),Syntax("Object"),null)
 let b = PrimitiveInheritanceOwner(BoundTypeUnit(2),Syntax("Parent"),a)
 let p = Probe()
 let x = p.check([a,b],Keys(),Identity("B"))
 let y = p.check([a,b],Keys(),Identity("A"))
 let n = p.count(b,Scope())
 let z = p.count(null,null)
 external { console.log(#{x},#{y},#{n},#{z}); }
} }
"""
        self.check(source, model, output='true false 2 0\n')

    def test_nullable_parent_lookup_self_host(self):
        binder = (CLI.parents[3] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
                  / 'PrimitiveInheritanceBinder.flat').read_text()
        overload = binder[binder.index('    selfOverload(BoundFunctionUnit'):binder.index('    sameSelfCallback(')]
        stage = binder[binder.index('    constructorStage(BoundFunctionUnit'):binder.index('    normalizeParent(BoundFunctionUnit')]
        lookup = binder[binder.index('    parentFunctionMatching('):binder.index('    returnsConvertTo(BoundStatement')]
        # Keep the narrowing and first dereference from normalizeChild, replacing
        # only the unrelated interface-validation path with a miss sentinel.
        start = binder.index('            let matchedParent = parentFunctionMatching')
        guard = binder[start:binder.index('                let interfaceMethod =', start)]
        hit = binder[binder.index('            let parent = matchedParent'):binder.index('            if (parentSlots &&')]
        model = '''package probe
class SemanticType { public kind() => "nullable"
 public value() => 1 }
class UserClassSemanticType extends SemanticType { public construct(visible Int declarationIdentity) {} }
class NullableSemanticType extends SemanticType { public construct(visible SemanticType underlyingType) {} }
class SemanticTypes { public static objectType() => SemanticType() }
class PrimitiveResolvedDeclarationContext { public qualifiedName(Int identity) => "flat/Object" }
class Params { public construct(visible Param first, visible Int count) {} }
class Param { public construct(visible Bool lazyParameter, visible SemanticType semanticType) {}
}
class BoundFunctionUnit { public construct(visible String name, visible Bool staticFunction, visible Bool abstractFunction,
 visible Bool asyncFunction, visible SemanticType returnType, visible Param param, visible Range range, visible Bool publicMethod,
 visible Bool constructorFunction, visible Declaration identity) {}
 public parameterValues() -> Params => Params(param,1) }
class Declaration { public construct(visible String declarationKind) {} }
class Range { public construct(visible Int snapshot, visible Int startTokenIndex) {} }
class PrimitiveClassSyntax { public construct(visible BoundFunctionUnit unit) {}
 public methodValues() -> BoundFunctionUnit[] => [unit] }
'''
        source = 'package probe\nclass Probe {\n    public ' + overload.strip() + '''
    sameParameters(Params left, Params right) => true
''' + stage + lookup + '''
    public normalize(BoundFunctionUnit[] parentFunctions, BoundFunctionUnit function) -> Int {
''' + guard + '''                return 0
            }
''' + hit + '''            return expectedResult.value()
    }
}
class Main { public static main() {
 let r = SemanticType()
 let a = BoundFunctionUnit("check",false,false,false,r,Param(false,r),Range(1,3),true,false,Declaration("instance-method"))
 let p = Probe()
 let c = UserClassSemanticType(1)
 let n = NullableSemanticType(r)
 let x = p.selfOverload(a,n,c,[a],[a],[PrimitiveClassSyntax(a)],null)
 let y = p.selfOverload(a,n,c,[a],BoundFunctionUnit[],[PrimitiveClassSyntax(a)],null)
 let hit = p.normalize([a],a)
 let miss = p.normalize(BoundFunctionUnit[],a)
 external { console.log(#{x},#{y},#{hit},#{miss}); }
} }
'''
        self.check(source, model, output='true false 1 0\n')

    def test_trait_read_defaults_and_aliases(self):
        model = '''package probe
trait Cursor<E> {
    visible E stepNext
    visible E current => null
}
'''
        source = '''package probe
class Empty implements Cursor<Int> {}
class Main { public static main() {
    let Cursor<Int> cursor = Empty()
    let Int result = cursor.stepNext
    let absent = cursor.current == null
    external { console.log(#{result}, #{absent}); }
} }
'''
        self.check(source, model, output='0 true\n')
        missing = source.replace('Cursor<Int>', 'Cursor<Entry>').replace('class Main', 'class Entry {}\nclass Main')
        missing = missing.replace('let Int result', 'let Entry result')
        self.check(missing, model, 'binding.local-initializer-type', (5, 39, 34, 41), line=6)
        self.check(missing.replace('Entry result', 'Entry? result'), model, output='null true\n')
        alias = source.replace('class Empty implements Cursor<Int> {}',
                               'class Box<T> implements Cursor<T> { public construct(visible T input) {} public T stepNext <=> input }')
        alias = alias.replace('Empty()', 'Box<Int>(42)')
        self.check(alias, model)
        self.check(alias.replace('visible T input', 'visible var T input').replace('public T stepNext', 'visible var T stepNext'), model)
        hidden = alias.replace('public T stepNext', 'private T stepNext')
        self.check(hidden, model, 'type.interface-visibility', (1, len(hidden.splitlines()[1]) + 1, 2, 28),
                   line=2, message="Missing visible property 'stepNext'")

    def test_distant_trait_read(self):
        model = 'package probe\ntrait Cursor<E> { visible E stepNext\n visible E current => null }\n'
        source = '''package probe
abstract class Base<A,B> {
    public construct(visible B payload) {}
    visible B stepNext => payload
}
abstract class Middle extends Base<Bool,Int> { public construct() => super(9) }
class Empty extends Middle implements Cursor<Int> { public construct() => super() }
class Main { public static main() {
    let child = Empty()
    let Cursor<Int> cursor = child
    let Int direct = child.stepNext
    let Int result = cursor.stepNext
    let absent = cursor.current == null
    external { console.log(#{direct}, #{result}, #{absent}); }
} }
'''
        field = source.replace('visible B payload', 'visible B stepNext').replace('    visible B stepNext => payload\n', '')
        for main in (source, field):
            self.check(main, model, output='9 9 true\n')
            generic = main.replace('Middle extends Base<Bool,Int> { public construct() => super(9)',
                                   'Middle<T> extends Base<Bool,T> { public construct(T value) => super(value)')
            self.check(generic.replace('extends Middle implements', 'extends Middle<Int> implements').replace(
                '=> super()', '=> super(9)'), model, output='9 9 true\n')
            self.check(main.replace('super(9) }', 'super(9)\n    visible Int stepNext => 8 }'), model, output='8 8 true\n')
        # Each edge resolves in its own file. The child's unrelated Base is not the declaring class.
        base, rest = source.split('abstract class Middle')
        middle, leaf = rest.split('class Empty')
        self.check('package probe\nimport mid/Middle\nclass Base {}\nclass Empty' + leaf, model, output='9 9 true\n',
                   extra=[('Middle.flat', 'package mid\nimport root/Base\nabstract class Middle' + middle),
                          ('Base.flat', base.replace('package probe', 'package root'))])

    def test_distant_trait_shadow(self):
        model = 'package probe\ntrait Cursor<E> { visible E stepNext }\n'
        source = '''package probe
abstract class Base<A,B> { public construct(visible B stepNext) {} }
abstract class Near extends Base<Bool,Int> { public construct() => super(9)
    private Int stepNext => 8 }
abstract class Middle extends Near { public construct() => super() }
class Empty extends Middle implements Cursor<Int> { public construct() => super() }
class Main { public static main() { let Cursor<Int> cursor = Empty() } }
'''
        for declaration, code, message in [('private Int stepNext => 8', 'visibility', 'Missing visible property'),
                                           ('private Int stepNext = 8', 'visibility', 'Missing visible property'),
                                           ('visible Bool stepNext => true', 'result', 'Invalid interface result for')]:
            self.check(source.replace('private Int stepNext => 8', declaration), model, 'type.interface-' + code,
                       (1, 84, 62, 81), line=6, message=message + " 'stepNext'")

    def test_nearest_member_beside_default(self):
        model = 'package probe\ntrait Ready<E> { visible Int ready => 0 }\n'
        source = '''package probe
class Root<A,B> { public construct(visible B ready) {} }
class Mid<T> extends Root<Bool,T> { public construct(T item) => super(item) {} MID }
class Child<T> extends Mid<T> implements Ready<T> { public construct(T item) => super(item) {} LOCAL }
class Main {
    public static once(Child<Int>? child) -> Child<Int>? { external { console.log('read'); } return child }
    public static main() {
        let child = Child<Int>(42)
        let Int direct = child.ready
        let Int? hit = once(child)?.ready
        let absent = once(null)?.ready == null
        external { console.log(#{direct}, #{hit}, #{absent}); }
    }
}
'''
        for mid, local, expected in [('', '', 42), ('visible Int ready = 7', '', 7),
                                     ('visible Int ready => 7', '', 7),
                                     ('visible Int ready => 7', 'override visible Int ready => 9', 9)]:
            with self.subTest(mid=mid, local=local):
                self.check(source.replace('MID', mid).replace('LOCAL', local), model,
                           output=f'read\nread\n{expected} {expected} true\n')

        # The inherited getter must still supply the trait call after the copy is removed.
        via_trait = source.replace('MID', 'visible Int ready => 7').replace('LOCAL', '').replace(
            'let Int direct = child.ready', 'let Ready<Int> view = child\n        let Int direct = view.ready')
        self.check(via_trait, model, output='read\nread\n7 7 true\n')
        hidden = source.replace('MID', 'private Int ready = 7').replace('LOCAL', '')
        self.check(hidden, model, error='binding.inaccessible-field', line=9, span=(26, 37, 130, 133))
        self.check(hidden.replace('let Int direct = child.ready', 'let Int direct = 0'), model,
                   error='binding.inaccessible-field', line=10, span=(24, 42, 136, 142))

    def test_field_beside_trait_default(self):
        model = 'package probe\ntrait Ready<E> { visible Bool ready => false }\n'
        source = '''package probe
class Base<E> {
    visible var Bool ready = true
    public advance() { ready = false }
}
class Child<E> extends Base<E> implements Ready<E> {}
class Main { public static main() {
    let child = Child<Int>()
    let Base<Int> base = child
    let Ready<Int> view = child
    let Child<Int>? maybe = child
    let a = child.ready
    let b = base.ready
    let c = view.ready
    let d = maybe?.ready
    external js { console.log(#{a}, #{b}, #{c}, #{d}); }
    child.advance()
    let x = child.ready
    let y = base.ready
    let z = view.ready
    external js { console.log(#{x}, #{y}, #{z}); }
} }
'''
        # Storage does not override a trait getter with a body.
        self.check(source, model, output='true true false true\nfalse false false\n')
        local = source.replace('class Base<E> {', 'class Base<E> implements Ready<E> {').replace(
            'extends Base<E> implements Ready<E>', 'extends Base<E>')
        self.check(local, model, output='true true false true\nfalse false false\n')
        getter = source.replace('implements Ready<E> {}',
                                'implements Ready<E> { override visible Bool ready => false }')
        self.check(getter, model, output='false true false false\nfalse false false\n')

    def test_inherited_trait_read(self):
        model = 'package probe\ntrait Cursor<E> { visible E stepNext }\n'
        source = '''package probe
abstract class Base<A,B> {
    public construct(visible B payload) {}
    visible B stepNext => payload
}
class Empty extends Base<Bool,Int> implements Cursor<Int> { public construct() => super(9) }
class Main { public static main() {
    let Cursor<Int> cursor = Empty()
    let Int result = cursor.stepNext
    external { console.log(#{result}); }
} }
'''
        self.check(source, model, output='9\n')
        self.check(source.replace(' B payload', ' B stepNext').replace('    visible B stepNext => payload\n', ''),
                   model, output='9\n')
        reference = source.replace('Int>', 'Entry>').replace('super(9)', 'super(Entry())')
        reference = reference.replace('class Main', 'class Entry { visible Int n = 9 }\nclass Main')
        self.check(reference.replace('cursor.stepNext', 'cursor.stepNext.n'), model, output='9\n')
        bad = source.replace('Bool,Int', 'Bool,Bool').replace('super(9)', 'super(true)')
        self.check(bad, model, 'type.interface-result', (1, len(bad.splitlines()[5]) + 1, 26, 51),
                   line=6, message="Invalid interface result for 'stepNext'")
        hidden = source.replace('visible B stepNext', 'private B stepNext')
        self.check(hidden, model, 'type.interface-visibility', (1, len(hidden.splitlines()[5]) + 1, 26, 51),
                   line=6, message="Missing visible property 'stepNext'")
        shadow = source.replace('public construct() => super(9)', 'public construct() { super(9); } private Int stepNext => 8')
        self.check(shadow, model, 'type.interface-visibility', (1, len(shadow.splitlines()[5]) + 1, 26, 58),
                   line=6, message="Missing visible property 'stepNext'")

    def test_visible_block_trait_read(self):
        model = 'package probe\ntrait Cursor<E> { visible E stepNext }\n'
        source = '''package probe
class Steps<E> implements Cursor<E> { public construct(visible E item) {} visible E stepNext { get { return item; } } }
class Main { public static main() {
    Cursor<Int> cursor = Steps<Int>(42)
    let Int value = cursor.stepNext
    external { console.log(#{value}); }
} }
'''
        hidden = source.replace('visible E stepNext { get { return item; } }',
                                'var E stepNext { get { return item; } set { item = value; } }')
        self.check(hidden, model, 'type.interface-visibility', (1, len(hidden.splitlines()[1]) + 1, 2, 41),
                   line=2, message="Missing visible property 'stepNext'")
        self.check(source, model, output='42\n')

    def test_applied_observation(self):
        contract = PAIR + '''trait Cursor<E> {
    visible E stepNext
    visible E current => null
}
'''
        source = '''package probe
class Walk<K,V> implements Cursor<Pair<K,V>> {
    public construct(visible Pair<K,V> item) {}
    visible Pair<K,V> stepNext => item
    visible Pair<K,V>? current => null
}
class Main {
    public static main() {
        let Cursor<Pair<Bool,Int>> cursor = Walk<Bool,Int>(Pair<Bool,Int>(true,42))
        let Pair<Bool,Int> entry = cursor.stepNext
        let missing = cursor.current == null
        external { console.log(#{entry.value}, #{missing}); }
    }
}
'''
        self.check(source, contract)
        self.check(source.replace('entry = cursor.stepNext', 'entry = cursor.current'), contract,
                   'binding.local-initializer-type', line=10, span=(9, 50, 96, 108))
        self.check(source.replace('Pair<K,V>? current', 'Pair<V,K>? current'), contract,
                   'type.interface-result', line=5, span=(5, 39, 44, 55))
        self.check(source.replace('Pair<K,V> stepNext', 'Pair<K,V>? stepNext'), contract,
                   'type.interface-result', line=4, span=(5, 40, 34, 45))

    def test_observed_zero(self):
        contract = '''package probe
trait Read<E> { visible E current => null }
'''
        source = '''package probe
class Zero implements Read<Int> { visible Int current => 0 }
class Empty implements Read<Int> {}
class Main { public static main() {
    let Read<Int> hit = Zero()
    let Read<Int> miss = Empty()
    let Int? value = hit.current
    let absent = miss.current == null
    external { console.log(#{value}, #{absent}); }
} }
'''
        self.check(source, contract, output='0 true\n')
        self.check(source.replace('Int? value', 'Int value'), contract,
                   'binding.local-initializer-type', line=7, span=(5, 32, 54, 61))

    def test_nested_private(self):
        source = '''package probe
class Table<K,V> {
    public construct(private V buckets) {}
    class Walk<A,B> {
        public read(Table<A,B> map) -> B => map.buckets
        public peek(Table<A,B>? map) -> B? => map?.buckets
    }
    public static class Peer {
        public static read(Table<Bool,Int> map) -> Int => map.buckets
    }
}
class Main { public static main() {
    let map = Table<Bool,Int>(42)
    let walk = Table.Walk<Bool,Int>()
    let item = walk.read(map)
    let missing = walk.peek(null) == null
    external { console.log(#{item}, #{missing}); }
} }
'''
        self.check(source)
        self.check(source.replace('-> B =>', '-> A =>'), error='type.return', line=5, span=(45, 56, 41, 44))
        self.check(source.replace('    class Walk', '}\nclass Stranger {\n    class Walk').replace('Table.Walk', 'Stranger.Walk'),
                   error='binding.inaccessible-field', line=7, span=(45, 56, 45, 48))
        self.check(source.replace('=> map.buckets\n    }', '=> this.buckets\n    }'),
                   error='binding.missing-receiver', line=9, span=(59, 71, 84, 87))

    def test_private_peer(self):
        source = '''package probe
class Box {
    class Left { public construct(private Int item) {} }
    public static class Right {
        public static read(Left peer) -> Int => peer.item
    }
    public static run() -> Int => Right.read(Left(42))
}
class Main { public static main() {
    let result = Box.run()
    external { console.log(#{result}); }
} }
'''
        self.check(source, output='42\n')
        foreign = '''package other
class Box { public construct(private Int item) {} }
'''
        other = '''package probe
import other/Box
class Stranger {
    class Right { public read(Box peer) -> Int => peer.item }
}
class Main { public static main() {} }
'''
        self.check(other, foreign, 'binding.inaccessible-field', line=4, span=(51, 60, 21, 24))
        self.check(other.replace('Box peer) -> Int => peer.', 'Box? peer) -> Int? => peer?.'),
                   foreign, 'binding.inaccessible-field', line=4, span=(53, 63, 23, 26))
        # The lexical class and selected field owner have the same simple name.
        twin = foreign.replace('class Box {', 'class Box { class Left {').replace(' {} }', ' {} } }')
        namesake = other.replace('class Right', 'class Left').replace('Box peer', 'Box.Left peer')
        self.check(namesake, twin, 'binding.inaccessible-field', line=4, span=(55, 64, 23, 26))

    def test_set_membership_keeps_element(self):
        model = '''package probe
class Key { public construct(visible Int id) {} }
'''
        source = '''package probe
class Bag<T> {
    public construct(visible T item) {}
    public contains(T value) -> Bool => item == value
    public same(Bag<T> other) -> Bool {
        let element = item
        return other.contains(element)
    }
}
class Main { public static main() {
    let key = Key(1)
    let left = Bag<Key>(key)
    let hit = left.same(Bag<Key>(key))
    let miss = left.same(Bag<Key>(Key(2)))
    external { console.log(#{hit}, #{miss}); }
} }
'''
        self.check(source, model, output='true false\n')
        self.check(source.replace('let element', 'Object element'), model,
                   'type.call-no-match', line=7, span=(16, 21, 46, 47))
        # The bare self parameter must also reject the original erased argument.
        raw = source.replace('Bag<T> other', 'Bag other').replace('let element', 'Object element')
        self.check(raw, model, 'type.call-no-match', line=7, span=(16, 21, 43, 44))

    def test_concrete_set_iterator(self):
        packages = Path(__file__).resolve().parents[2]
        data = packages / 'Datastruct/src/flat/datastruct/HashSet.flat'
        core = packages / 'Flat-Core/src/flat/datastruct/list/Iterator.flat'
        model = core.read_text().replace('package flat/datastruct/list', 'package probe').replace(
            'trait<E>', 'trait Iterator<E>') + '\nclass NoSuchElementException {}\n'
        observation = core.with_name('IteratorObservation.flat').read_text()
        model += observation.replace('package flat/datastruct/list', '').replace(
            'class<E>', 'class IteratorObservation<E>')
        # Keep the actual nested cursor and supply a deterministic sparse layout.
        source = '''package probe
class HashSet<T> {
    public construct(private T[][] buckets, visible Int count) {}
    visible HashSetIterator<T> iterator => HashSetIterator(this)
'''
        text = data.read_text()
        source += text[text.index('    class HashSetIterator'):]
        source += '''class Main { public static main() {
    let set = HashSet<Int>([Int[], [0, 2], Int[], [3]], 3)
    let cursor = set.iterator
    let before = cursor.current
    let first = cursor.next
    let Int zero = cursor.stepNext
    let second = cursor.stepNext
    let last = cursor.stepNext
    let prev = cursor.previous
    let after = cursor.next
    external { console.log(#{before}, #{first}, #{zero}, #{second}, #{last}, #{prev}, #{after}); }
} }
'''
        self.check(source, model, output='null 0 0 2 3 2 null\n')
        self.check(source.replace('let before', 'let Int before'), model,
                   'binding.local-initializer-type', line=82, span=(5, 36, 402, 409))
