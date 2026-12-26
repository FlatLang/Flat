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
