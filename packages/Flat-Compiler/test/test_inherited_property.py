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

    def test_nested_child(self):
        self.check()

    def test_inaccessible_and_absent_fields(self):
        self.check('hidden', 'binding.inaccessible-field')
        self.check('shared', 'binding.unresolved-member')
        self.check('missing', 'binding.unresolved-member')
