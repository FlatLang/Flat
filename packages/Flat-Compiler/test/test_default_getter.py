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
    def check(self, source=MAIN, span=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp, name + '.flat') for name in ('Main', 'Matcher', 'Result', 'Test')]
            for path, text in zip(files, (source, MATCHER, RESULT, TEST)):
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
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'false\ntrue\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(Path(record['source']).resolve(), files[0].resolve())
                    self.assertEqual(record['code'], 'type.call-no-match')
                    line, column, end, first, last = span
                    self.assertEqual(record['range'], dict(startLine=line, startColumn=column, endLine=line,
                                                          endColumn=end, startTokenIndex=first, endTokenIndex=last))

    def test_default_getters(self):
        self.check()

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
