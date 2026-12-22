"""Inherited callbacks on the applied nested receiver used by emission cancellation."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
FUTURE = '''package probe
class Future<T> {
    public onCancel(action()) { action() }
    public cancel() { external { console.log('cancel'); } }
    public run(T item, fn(T value) -> Int) -> Int { return fn(item) }
    public static create<U>() => Child<U>()
    public static class Child<U> extends Future<U> {}
}
'''
MAIN = '''package probe
class Main {
    public static submit(Future.Child<Int> completion, Future<Bool> task) {
        completion.onCancel({ task.cancel() })
        let n = completion.run(6, { _ + 1 })
        external { console.log(#{n}); }
    }
    public static main() { submit(Future.create<Int>(), Future<Bool>()) }
}
'''


class InheritedCallback(unittest.TestCase):
    def check(self, source=MAIN, error=None, model=FUTURE):
        with tempfile.TemporaryDirectory() as tmp:
            main, future = Path(tmp, 'Main.flat'), Path(tmp, 'Future.flat')
            main.write_text(source)
            future.write_text(model)
            for first, second in ((main, future), (future, main)):
                with self.subTest(first=first.name, error=error):
                    out = first.with_suffix('.js')
                    result = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.call-no-match')
                        self.assertIn("No overload of 'run'", record['message'])
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        self.assertEqual(record['range']['startLine'], 5)
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True,
                                                                 timeout=10), 'cancel\n7\n')

    def test_direct_callback_beats_ancestor_with_wider_parameter(self):
        model = FUTURE.replace('public static class Child<U> extends Future<U> {}', '''
    public pick(fn(Int n, Future<T> owner) -> Int) -> Int { return 8 }
    public static class Child<U> extends Future<U> {
        public pick(fn(Int n, Child<U> owner) -> Int) -> Int { return 7 }
    }''')
        self.check(MAIN.replace('completion.run(6, { _ + 1 })', 'completion.pick({ 7 })'), model=model)

    def test_inherited_calls(self):
        self.check()

    def test_bad_contracts(self):
        for arg in ('false, { _ + 1 }', '6, { false }', '6, (a, b) => 7'):
            self.check(MAIN.replace('6, { _ + 1 }', arg), arg)
