"""Applied nested receivers retain inherited storage and getter identities."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
FUTURE = '''package probe
class Future<T> {
    visible var Bool completed = true
    visible Bool ready => completed
    var Bool hidden = false
    static Bool shared = false
    public static create<U>() => Child<U>()
    public static class Child<U> extends Future<U> {}
}
'''
MAIN = '''package probe
class Main {
    var Future.Child<Main> completion = Future.create<Main>()
    visible Bool completed => completion.completed
    visible Bool ready => completion.ready
    public static main() {
        let pending = Main()
        let done = pending.completed
        let ready = pending.ready
        external js { console.log(#{done}, #{ready}); }
    }
}
'''


class InheritedProperty(unittest.TestCase):
    def check(self, name='completed', code=None):
        with tempfile.TemporaryDirectory() as tmp:
            main, future = Path(tmp) / 'Main.flat', Path(tmp) / 'Future.flat'
            main.write_text(MAIN.replace('completion.completed', 'completion.' + name))
            future.write_text(FUTURE)
            for first, second in [(main, future), (future, main)]:
                with self.subTest(first=first.name, name=name):
                    out = first.with_suffix('.js')
                    result = subprocess.run(['node', CLI, first, second, '-target', 'es6',
                                             '-main', 'probe/Main', '-o', out], cwd=tmp,
                                            capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not code:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True,
                                         timeout=10), 'true true\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines()
                                  if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    record, = report['records']
                    self.assertEqual(record['code'], code)
                    self.assertIn(name, record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endColumn']),
                                     (4, 31, 42 + len(name)))

    def test_invalid_generic_override(self):
        model = 'package probe\ntrait Read<E> { visible E head }\n'
        source = '''package probe
abstract class Base<A,B> {
    visible var B? stored
    public var B head { get { return null; } set { stored = value; } }
}
abstract class Mid<X,Y> extends Base<Y,X> { public construct(visible X item) {} visible Bool head => true }
class Child<T> extends Mid<T,Bool> implements Read<T> { public construct(T x) => super(x) }
class Main { public static main() {
    let child = Child<Int>(42)
    let Read<Int> view = child
    let Int a = child.head
    let Int b = view.head
    external { console.log(#{a}, #{b}); }
} }
'''
        with tempfile.TemporaryDirectory() as tmp:
            main, trait = Path(tmp, 'Main.flat'), Path(tmp, 'Cursor.flat')
            trait.write_text(model)
            for valid in (False, True):
                main.write_text(source.replace('Bool head => true', 'X head => item') if valid else source)
                for order in ((main, trait), (trait, main)):
                    with self.subTest(valid=valid, first=order[0].name):
                        out = Path(tmp, f'{valid}-{order[0].stem}.js')
                        run = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                             cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = run.stdout + run.stderr
                        if valid:
                            self.assertEqual(run.returncode, 0, log[-800:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42 42\n')
                            continue
                        self.assertEqual(run.returncode, 1)
                        self.assertFalse(out.exists())
                        self.assertFalse(out.with_suffix('.js.flat-incremental.json').exists())
                        report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                        self.assertTrue(report['complete'], report)
                        self.assertTrue(report['cleanupSettled'])
                        self.assertFalse(report['cancelled'])
                        self.assertIn(":instance-method:17:declaration:instance-method:head]", log)
                        self.assertEqual(report['diagnosticCount'], 1)
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.invalid-override')
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        self.assertEqual(record['range'], dict(startLine=6, startColumn=81, endLine=6, endColumn=106,
                                                               startTokenIndex=61, endTokenIndex=66))
                        self.assertIn("Invalid override 'head'", record['message'])
                        self.assertIn(":Mid:0:X', actual 'primitive:Bool', matching parameters: true", record['message'])

    def test_inherited_iterator_storage(self):
        base = '''package probe
class Cursor<E> {
    public construct(visible E item) {}
    visible E stepNext => item
}
class Base<A,B> { public construct(visible Cursor<B> iterator) {} visible B stepNext => iterator.stepNext }
'''
        child = '''package probe
class Take<T> extends Base<Bool,T> {
    public construct(Cursor<T> input) => super(input)
    override visible T stepNext => iterator.stepNext
}
class Main {
    public static main() {
        let take = Take<Int>(Cursor<Int>(42))
        let result = take.stepNext
        external js { console.log(#{result}); }
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            parent, main = Path(tmp) / 'Base.flat', Path(tmp) / 'Main.flat'
            parent.write_text(base)
            for source, error in [(child, None), (child.replace('visible T stepNext', 'visible Bool stepNext'), 'type.return'),
                                  (child.replace('Cursor<Int>(42)', 'Cursor<Bool>(false)'), 'type.call-no-match')]:
                main.write_text(source)
                for files in ((parent, main), (main, parent)):
                    out = files[0].with_suffix('.js')
                    out.unlink(missing_ok=True)
                    result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        report = next(json.loads(line) for line in log.splitlines()
                                      if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        record, = report['records']
                        self.assertEqual(record['code'], error)
                        self.assertEqual(record['range']['startLine'], 4 if error == 'type.return' else 8)
                    else:
                        self.assertEqual(result.returncode, 0, log[-1100:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n')

    def test_real_take_iterator(self):
        packages = CLI.parents[3]
        stream = packages / 'Stream/src/flat/stream'
        core = packages / 'Flat-Core/src/flat/datastruct/list'
        production = [core / 'Iterator.flat', core / 'IteratorObservation.flat',
                      core / 'NoSuchElementException.flat',
                      stream / 'StreamIterator.flat', stream / 'TakeIterator.flat']
        source = '''package flat/stream
import flat/datastruct/list
class Source<T> implements Iterator<T> {
    public construct(visible T item) {}
    visible T stepNext => item
    visible Bool hasNext => true
}
class Main {
    public static main() {
        let Iterator<Int> src = Source<Int>(42)
        let take = TakeIterator<Int>(src, 1)
        let value = take.stepNext
        external js { console.log(#{value}); }
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            base = Path(tmp) / 'Exception.flat'
            base.write_text('package flat/exception\nclass Exception { public construct(String message) {} }\n')
            files = [main, *production, base]
            fixed = source.replace('Source<T> implements Iterator<T>', 'Source implements Iterator<Int>').replace(
                'visible T ', 'visible Int ').replace('Source<Int>', 'Source')
            for variant, error in [(source, None), (fixed, None),
                    (source.replace('(src, 1)', '(Source<Int>(42), 1)'), None),
                    (source.replace('Source<Int>(42)', 'Source<Bool>(false)'), 'binding.local-initializer-type'),
                    (source.replace(' implements Iterator<T>', ''), 'binding.local-initializer-type'),
                    (source.replace('(src, 1)', '(Source<Bool>(false), 1)'), 'type.call-no-match')]:
                main.write_text(variant)
                for inputs in (files, files[::-1]):
                    out = main.with_suffix('.js')
                    out.unlink(missing_ok=True)
                    result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'flat/stream/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        report = next(json.loads(line) for line in log.splitlines()
                                      if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        record, = report['records']
                        self.assertEqual(record['code'], error)
                        self.assertEqual(record['range']['startLine'], 11 if error == 'type.call-no-match' else 10)
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n')

    def test_covariant_iterator_result(self):
        contracts = '''package probe
trait Cursor<T> { visible T stepNext => null }
trait Sequence<T> { visible Cursor<T> iterator }
'''
        body = '''package probe
class Concrete<E> implements Cursor<E> {
    public construct(visible E item) {}
    visible E stepNext => item
}
class Values<E> implements Sequence<E> {
    public construct(visible E item) {}
    visible Concrete<E> iterator => Concrete<E>(item)
}
class Main {
    public static main() {
        let Sequence<Int> values = Values<Int>(42)
        let result = values.iterator.stepNext
        external js { console.log(#{result}); }
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            main, traits = Path(tmp) / 'Main.flat', Path(tmp) / 'Traits.flat'
            traits.write_text(contracts)
            for variant in (body, body.replace(' implements Cursor<E>', ''),
                            body.replace('Concrete<E> iterator => Concrete<E>(item)',
                                         'Concrete<Bool> iterator => Concrete<Bool>(false)')):
                main.write_text(variant)
                for files in ((main, traits), (traits, main)):
                    out = main.with_suffix('.js')
                    out.unlink(missing_ok=True)
                    result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if variant == body:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n')
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        self.assertIn("Invalid interface result for 'iterator'", log)

    def test_nested_external_receiver(self):
        nested = FUTURE.replace('extends Future<U> {}', '''extends Future<U> {
        public show() { external js { console.log(#{hidden}, #{completed}); } }
    }''')
        with tempfile.TemporaryDirectory() as tmp:
            main, future = Path(tmp) / 'Main.flat', Path(tmp) / 'Future.flat'
            main.write_text('package probe\nclass Main { public static main() { Future.create<Int>().show() } }')
            outside = nested.replace('    public static class Child', '}\nclass Child').rstrip()[:-1]
            for variant in (nested, nested.replace('#{hidden}', '#{missing}'), outside):
                future.write_text(variant)
                for files in ((main, future), (future, main)):
                    out = main.with_suffix('.js')
                    out.unlink(missing_ok=True)
                    result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if variant == nested:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'false true\n')
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        self.assertIn('Unknown interpolation root', log)

    def test_nested_child(self):
        self.check()

    def test_inaccessible_and_absent_fields(self):
        self.check('hidden', 'binding.inaccessible-field')
        self.check('shared', 'binding.unresolved-member')
        self.check('missing', 'binding.unresolved-member')


GETTER_MODEL = '''package probe
class SourceRange {}
class TypeHierarchyComponent {}
class SemanticType { public construct(visible String label) {} public kind() -> String => label }
class GenericInstanceSemanticType extends SemanticType { public construct() { super("generic-instance") } }
class NullableSemanticType extends SemanticType { public construct(SemanticType base) { super("nullable") } }
class TypeDiagnostic { public construct(visible String message) {} }
class TypeConversion {}
class CallableSignature {
    public construct(visible SemanticType result) {}
    public instantiateReceiver(GenericInstanceSemanticType view) -> CallableSignature => this
    public receiverType() -> SemanticType => result
}
class CallCheckResult {
    public construct(CHECK_SLOTS) {}
    visible Bool valid => diagnostic == null
    public argumentConversions() -> TypeConversion[] => TypeConversion[]
}
class CallTypeChecker {
    public static check(CALL_SLOTS) -> CallCheckResult {
        if (target.result.kind() == "bad") return CallCheckResult(target, TypeConversion[], target.result, TypeDiagnostic("getter mismatch"))
        return CallCheckResult(target, TypeConversion[], target.result)
    }
}
class TypeConversions {
    public static classifyReceiver(SemanticType present, SemanticType owner, TypeHierarchyComponent? hierarchy = null) -> TypeConversion {
        external js { console.log(#{owner.label.text}); }
        return TypeConversion()
    }
}
class BoundExpression {}
class BoundCallExpression extends BoundExpression {
    public construct(BOUND_SLOTS) {
        external js { console.log(#{semanticType.label.text}, #{safeAccess}); }
    }
}
class Exception {
    public construct(String? message = "") {
        let text = message ?: "missing"
        external js { console.log(#{text.text}); }
    }
}
'''
GETTER_MAIN = '''package probe
class Main {
    read(CallableSignature selected, SemanticType? declaring, Bool guarded, BoundExpression child,
        SemanticType present, SourceRange range, TypeHierarchyComponent hierarchy) -> BoundExpression? => null {
        let view = declaring
        if (!view) return null
        let getter = selected
        if (!getter) return null
TAIL
    }
    public static main() {
        let reader = Main()
        let site = SourceRange()
        let graph = TypeHierarchyComponent()
        let child = BoundExpression()
        let value = SemanticType("value")
        reader.read(CallableSignature(value), value, false, child, value, site, graph)
        reader.read(CallableSignature(value), GenericInstanceSemanticType(), true, child, value, site, graph)
        reader.read(CallableSignature(SemanticType("unit")), value, true, child, value, site, graph)
        try { reader.read(CallableSignature(SemanticType("bad")), value, false, child, value, site, graph) } catch (Exception e) {}
    }
}
'''


class GetterTail(unittest.TestCase):
    def test_checked_getter(self):
        import test_guard_write
        from test_accessor_signature import STRING
        from test_array_signatures import BINDER

        packages = BINDER.parents[6]
        types = packages / 'Flat-Type-System/src/flat/semantic/types'
        bound = packages / 'Flat-Bound-IR/src/flat/bound/BoundCallExpression.flat'
        model = GETTER_MODEL
        for marker, path, start in [('CHECK_SLOTS', types / 'CallCheckResult.flat', 'public construct('),
                                    ('CALL_SLOTS', types / 'CallTypeChecker.flat', 'public static check('),
                                    ('BOUND_SLOTS', bound, 'public construct(')]:
            model = model.replace(marker, path.read_text().split(start, 1)[1].split(')', 1)[0])
        self.assertIn('public receiverType() -> SemanticType {', (types / 'CallableSignature.flat').read_text())
        body = BINDER.read_text().split('    inheritedRead(', 1)[1].split('\n    }', 1)[0]
        tail = body[body.index('        let target = view.kind()'):]
        self.assertIn('checked.target.receiverType()', tail)
        test_guard_write.GuardWrite.check(self, GETTER_MAIN.replace('TAIL', tail), support=model,
                                          extra=[('String.flat', STRING)],
                                          expected='value\nvalue false\nvalue\nnullable true\nunit\nunit true\ngetter mismatch\n')


class IteratorObservation(unittest.TestCase):
    core = CLI.parents[3] / 'Flat-Core/src'

    def compile_probe(self, root, files):
        return subprocess.run(['node', CLI, *files, '-target', 'es6', '-main',
                               'flat/datastruct/list/Main', '-o', root / 'program.js'],
                              cwd=root, text=True, capture_output=True, timeout=1800)

    def test_observe_real_core(self):
        # Array.get is supplied by the actual indexer, not a stand-in method.
        core = sorted(p for p in self.core.rglob('*.flat')
                      if '_Test' not in p.name and not p.name.endswith(('.java.flat', '.c.flat')))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            main = root / 'Main.flat'
            main.write_text('''package flat/datastruct/list
class Minimal<T> implements Iterator<T> {
    public construct(visible T item) {}
    visible T stepNext => item
    visible Bool hasNext => true
}
class Legacy<T> implements Iterator<T> {
    public construct(visible T item) {}
    visible T stepNext => item
    visible T next => item
    visible Bool hasNext => true
}
class Main { public static main() {
    let Iterator<Int> old = Minimal<Int>(42)
    let unsupported = old.observe() == null && old.hasNext
    let item = old.stepNext
    let Iterator<Bool> legacy = Legacy<Bool>(false)
    let flag = legacy.observe()
    if (flag != null) {
        let Bool value = flag.value
        external js { console.log(#{unsupported}, #{item}, #{value} === false); }
    }
    let Int? missing = null
    let Int? zero = 0
    let Int?[] values = [missing, zero]
    let src = ArrayIterator<Int?>(values)
    let Iterator<Int?> it = src
    let a = src.observe()
    let b = it.observe()
    if (a != null) {
        let Int? x = a.value
        external js { console.log(#{x} === null); }
    }
    if (b != null) {
        let Int? y = b.value
        external js { console.log(#{y} === null); }
    }
    let before = src.position
    let first = it.stepNext
    let c = it.observe()
    if (c != null) {
        let Int? v = c.value
        external js { console.log(#{v} === 0); }
    }
    let middle = src.position
    let second = src.stepNext
    let done = it.observe() == null && src.observe() == null
    let after = src.position
    let current = it.current
    external js { console.log(#{before}, #{first} === null, #{middle}, #{second} === 0, #{done}, #{after}, #{current} === 0); }
} }
''')
            files = [main, *core]
            for i, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    dest = root / str(i)
                    dest.mkdir()
                    result = self.compile_probe(dest, order)
                    self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1200:])
                    output = subprocess.check_output(['node', dest / 'program.js'], text=True, timeout=15)
                    self.assertEqual(output, 'true 42 true\ntrue\ntrue\ntrue\n0 true 1 true true 2 true\n')

    def test_nullable_payload_stays_optional(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            main = root / 'Main.flat'
            main.write_text('''package flat/datastruct/list
class Main { public static main() {
    let IteratorObservation<Int?>? pending = IteratorObservation<Int?>(null)
    if (pending != null) {
        let Int required = pending.value
    }
} }
''')
            files = [main, self.core / 'flat/datastruct/list/IteratorObservation.flat']
            for order in (files, files[::-1]):
                for prior in (None, b'previous\r\n\x00\xff'):
                    with self.subTest(first=order[0].name, prior=prior), tempfile.TemporaryDirectory() as dest:
                        target = Path(dest).resolve()
                        out = target / 'program.js'
                        if prior is not None:
                            out.write_bytes(prior)
                        result = self.compile_probe(target, order)
                        log = result.stdout + result.stderr
                        self.assertEqual(result.returncode, 1, log[-1200:])
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        record, = report['records']
                        self.assertEqual(record['code'], 'binding.local-initializer-type')
                        self.assertEqual(record['range']['startLine'], 5)
                        self.assertTrue(report['cleanupSettled'])
                        self.assertEqual(list(target.iterdir()), [] if prior is None else [out])
                        if prior is not None:
                            self.assertEqual(out.read_bytes(), prior)
