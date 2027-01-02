"""Applied generic arguments must inform a callback before binding its body."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MODEL = '''package probe
class Lexeme extends Object { public construct(visible Int value) {} visible Lexeme location => this }
class List<T> {
    public construct(visible T item) {}
    public zip<U, Out>(List<U> other, zipper(T a, U e, Int i, List<T> left, List<U> right) -> Out) -> Out {
        return zipper(item, other.item, 7, this, other)
    }
}
class Items<T> extends List<T> { public construct(T value) { super(value) } }
'''
TEST = '''package flat/test
class Test<X> {
    public construct(visible X data) {}
    public static expect<T>(T obj) -> Test<T> => Test<T>(obj)
    public toBe(X other, String message) -> Bool {
        external js { console.log(#{message}); }
        return true
    }
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let actual = Items<Lexeme>(Lexeme(3))
        let expected = Items<Lexeme>(Lexeme(4))
        let checkLocation = true
        actual.zip(expected, (a, e, i) => {
            BODY
        })
    }
}
'''
BODY = '''expect(a.value).toBe(e.value, "#{a.value}:#{e.value}:#{i}")
            if (checkLocation) { expect<Object>(a.location).toBe(e.location, "checked") }'''


class ZipCallback(unittest.TestCase):
    def check(self, body, expected, main=MAIN, model=MODEL, negative_end=None):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp, n + '.flat') for n in ('Main', 'Model', 'Test', 'Object')]
            for path, text in zip(paths, (main.replace('BODY', body), model, TEST, "package flat\nclass Object {}\n")):
                path.write_text(text)
            for i, files in enumerate((paths, paths[::-1])):
                with self.subTest(order=i):
                    out = Path(tmp, f'out{i}.js')
                    r = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main',
                                        '-default-static-import', 'flat/test/Test', '-o', out],
                                       cwd=tmp, capture_output=True, text=True, timeout=90)
                    if negative_end is not None:
                        self.assertNotEqual(r.returncode, 0)
                        self.assertFalse(out.exists())
                        batch, = [json.loads(line) for line in r.stdout.splitlines()
                                  if line.startswith('{"schema":"flat.compiler.diagnostics.v1"')]
                        record, = batch['records']
                        self.assertEqual(record['code'], 'type.call-no-match', record)
                        self.assertEqual(record['message'], "No overload of 'zip' accepts the supplied receiver and arguments")
                        self.assertTrue(batch['complete'] and batch['cleanupSettled'])
                        self.assertEqual(record['range'], dict(startLine=7, startColumn=9,
                            endLine=10, endColumn=11, startTokenIndex=41, endTokenIndex=negative_end))
                        continue
                    self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-800:])
                    run = subprocess.run(['node', '--unhandled-rejections=strict', out], cwd=tmp,
                                         capture_output=True, text=True, timeout=10, check=True)
                    self.assertEqual(run.stdout.strip(), expected)

    def test_parameters(self):
        self.check('external js { console.log(#{a.value}, #{e.value}, #{i}, #{checkLocation}); }', '3 4 7 true')

    def test_interpolation(self):
        self.check('let text = "#{a.value}:#{e.value}:#{i}"; external js { console.log(#{text}); }', '3:4:7')

    def test_expect(self):
        self.check('expect(a.value).toBe(e.value, "ok"); let done = true', 'ok')

    def test_explicit(self):
        self.check('if (checkLocation) { expect<Object>(a.location).toBe(e.location, "checked") }', 'checked')

    def test_combined(self):
        self.check(BODY, '3:4:7\nchecked')

    def test_wrong_parameter(self):
        self.check(BODY, None, MAIN.replace('(a, e, i)', '(a, Bool e, i)'), negative_end=98)

    def test_unresolved_parameter(self):
        self.check(BODY.replace('e.value', 'missing.value', 1), None, negative_end=97)

    def test_exact_overload_wins(self):
        overload = """    public zip<U, Out>(Items<U> other, zipper(T a, U e, Int i, List<T> left, List<U> right) -> Out) -> Out {
        return zipper(item, other.item, 9, this, other)
    }
"""
        self.check(BODY, '3:4:9\nchecked', model=MODEL.replace('    public zip', overload + '    public zip'))


class ProjectionSnapshot(unittest.TestCase):
    def test_required_assignment(self):
        # Compile the actual admission edge, not a hand-written equivalent.
        types = CLI.parents[3] / 'Flat-Type-System/src/flat/semantic/types'
        inference = (types / 'GenericInference.flat').read_text()
        source = inference.split('\n    static inferEvidence(', 1)[1].split('\n    }', 1)[0]
        start = source.index('var SemanticType actual = actualTypes[index]')
        edge = source[start:source.index('            if (!unify(formal, actual,', start)]
        model = '''package probe
class SemanticType {
    public construct(visible Int id, visible String kindName = "generic-instance") {}
    public kind() -> String => kindName
    visible SemanticType declarationType => this
    public value() -> Int => id
}
class Hierarchy { public construct(visible SemanticType? result) {} }
'''
        main = '''package probe
class Main {
    static projectedArgument(SemanticType source, SemanticType target, Hierarchy h) -> SemanticType? => h.result
    static failed(String code, String reason, Int range) -> Int => -1
    static check(SemanticType sourceValue, SemanticType formal, Hierarchy hierarchy) -> Int {
        let range = 1
        var Int index = 0
        while (index < 1) {
            EDGE
            return actual.id
        }
        return 0
    }
    public static main() {
        let a = SemanticType(1)
        let b = SemanticType(2)
        let missing = check(a, b, Hierarchy(null))
        let present = check(a, b, Hierarchy(b))
        let skipped = check(SemanticType(3, "null"), SemanticType(4, "nullable"), Hierarchy(null))
        external js { console.log(#{missing}, #{present}, #{skipped}); }
    }
}
'''.replace('EDGE', edge.replace('actualTypes[index]', 'sourceValue').replace('(GenericInstanceSemanticType)', ''))
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp, name + '.flat') for name in ('Main', 'Model')]
            for path, text in zip(paths, (main, model)):
                path.write_text(text)
            for i, order in enumerate((paths, paths[::-1])):
                with self.subTest(order=i):
                    out = Path(tmp, f'out{i}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=90)
                    self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-800:])
                    self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10), '-1 2 0\n')

    def test_diamond(self):
        model = '''package probe
trait Base<T> {}
trait Left<T> implements Base<T> {}
trait Right<T> implements Base<T> {}
class Leaf<T> implements Left<T>, Right<T> {}
class Missing<T> {}
class Probe {
    public combine<T>(Base<T> input, callback(Int i) -> Int) -> Int { return callback(7) }
}
'''
        main = '''package probe
class Main {
    public static main() {
        let n = Probe().combine(Leaf<Int>(), i => i)
        external js { console.log(#{n}); }
    }
}
'''
        for case, source, dependency in [('agree', main, model),
                ('missing', main.replace('Leaf<Int>', 'Missing<Int>'), model),
                ('conflict', main, model.replace('Left<T>, Right<T>', 'Left<T>, Right<Bool>'))]:
            with tempfile.TemporaryDirectory() as tmp:
                files = [Path(tmp, name + '.flat') for name in ('Main', 'Model')]
                for path, text in zip(files, (source, dependency)):
                    path.write_text(text)
                for i, order in enumerate((files, files[::-1])):
                    with self.subTest(case=case, order=i):
                        out = Path(tmp, f'out{i}.js')
                        r = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                           cwd=tmp, capture_output=True, text=True, timeout=90)
                        if case == 'agree':
                            self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-800:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '7\n')
                        else:
                            self.assertNotEqual(r.returncode, 0)
                            self.assertFalse(out.exists())
                            batch, = [json.loads(line) for line in r.stdout.splitlines()
                                      if line.startswith('{"schema":"flat.compiler.diagnostics.v1"')]
                            record, = batch['records']
                            self.assertEqual(record['code'], 'type.call-no-match', record)
                            self.assertEqual(record['range']['startLine'], 4)

    def test_nullable_scope_snapshot(self):
        binder = CLI.parents[3] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveControlStatementBinder.flat'
        text = binder.read_text()
        start = text.index('let scope = currentTypeResolver?.declarationContext', text.index('    classExpression('))
        guard = text[start:text.index('return currentExpressions.bindScopedExpression', start)]
        model = '''package probe
class Scope {
    public visibleCandidates(Int name, Int site) -> Result => Result()
    public staticDefaultOwners(Int name, Int site) -> Result => Result()
    public hasStaticImports() -> Bool => false
}
class Result { visible Bool isEmpty = true; visible Bool isNotEmpty = true }
class Resolver { public construct(visible Scope? declarationContext) {} }
class Application {
    visible Bool bareApplication = true
    visible Int typeName = 1
    visible Int range = 2
    public namedArgumentValues() -> Result => Result()
}
'''
        main = '''package probe
class Main {
    public static check(Resolver? currentTypeResolver) -> Bool {
        let application = Application()
        GUARD return true
        return false
    }
    public static main() {
        let absent = check(null)
        let empty = check(Resolver(null))
        let present = check(Resolver(Scope()))
        external js { console.log(#{absent}, #{empty}, #{present}); }
    }
}
'''.replace('GUARD', guard.replace('!locals.any({ _.name == application.typeName }) &&', ''))
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp, name + '.flat') for name in ('Main', 'Model')]
            for path, text in zip(files, (main, model)):
                path.write_text(text)
            for i, order in enumerate((files, files[::-1])):
                with self.subTest(order=i):
                    out = Path(tmp, f'out{i}.js')
                    r = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                       cwd=tmp, capture_output=True, text=True, timeout=90)
                    self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-800:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'false false true\n')
