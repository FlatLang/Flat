"""A selected Future result is not a JS promise. Bind its get exactly once."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
FUTURE = '''package flat/future
class Future<T> {
    public construct(visible T item) {}
    public async get() -> T {
        external js { console.log('get'); queueMicrotask(() => console.log('tick')); }
        return item
    }
}
'''
MAIN = '''package probe
import flat/future/Future
class Result<T> { public construct(visible T value) {} }
class Chunk { visible Int id = 42 }
class Flow<T> {
    public construct(visible Future<Result<T>> pending) {}
    public receive() -> Future<Result<T>> {
        external js { console.log('receive'); }
        return pending
    }
}
class Pipeline {
    public construct(visible Flow<Result<Chunk>> output) {}
}
class Main {
    public static async main() {
        let pending = Future<Result<Result<Chunk>>>(Result<Result<Chunk>>(Result<Chunk>(Chunk())))
        let pipeline = Pipeline(Flow<Result<Chunk>>(pending))
        let first = pipeline.output.receive()
        let second = pipeline.output.receive()
        let firstChunk = (Chunk)first.value.value
        let secondChunk = (Chunk)second.value.value
        let held = pipeline.output.receive()$
        external js { console.log(#{firstChunk.id}, #{secondChunk.id}, #{held} === #{pending}); }
    }
}
'''


class FutureReceive(unittest.TestCase):
    def check_orders(self, main=MAIN, future=FUTURE, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp, name + '.flat') for name in ('Main', 'Future')]
            for path, source in zip(paths, (main, future)):
                path.write_text(source)
            for i, order in enumerate((paths, paths[::-1])):
                with self.subTest(order=i):
                    out = Path(tmp, f'run{i}.js')
                    run = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                         cwd=tmp, capture_output=True, text=True, timeout=60)
                    if error:
                        self.assertNotEqual(run.returncode, 0)
                        self.assertFalse(out.exists())
                        batch, = [json.loads(line) for line in run.stdout.splitlines()
                                  if line.startswith('{"schema":"flat.compiler.diagnostics.v1"')]
                        self.assertEqual([r['code'] for r in batch['records']], [error], batch)
                        continue
                    self.assertEqual(run.returncode, 0, (run.stdout + run.stderr)[-1500:])
                    result = subprocess.run(['node', '--unhandled-rejections=strict', out], cwd=tmp,
                                            check=True, capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.stdout.splitlines(), ['receive', 'get', 'tick'] * 2 + ['receive', '42 42 true'])

    def test_chain(self):
        self.check_orders()

    def test_suppressed_is_not_payload(self):
        self.check_orders(MAIN.replace('first = pipeline.output.receive()', 'first = pipeline.output.receive()$'),
                          error='binding.unresolved-member')

    def test_not_by_name(self):
        self.check_orders(MAIN.replace('flat/future', 'other'), FUTURE.replace('flat/future', 'other'),
                          'binding.unresolved-member')

    def test_sync_scope(self):
        self.check_orders(MAIN.replace('async main', 'main'), error='semantic.invalid-await')
