"""Explicit await must reuse the selected async call's single suspension."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Partition {
    public lookup(Int name) -> Partition {
        external js { console.log('lookup', #{name}); }
        return this
    }
    public async get() -> Int {
        external js { console.log('get'); queueMicrotask(() => { console.log('tick'); queueMicrotask(() => console.log('next')); }); }
        return 41
    }
    public get(Int value) -> Int => value
    public async fail() -> Int { throw this }
}
class Main {
    public static async main() {
        let partition = Partition()
        let name = 7
        let result = await partition.lookup(name).get()
        external js { console.log('result', #{result} + 1); }
        try { let never = await partition.fail() }
        catch (Object caught) { external js { if (#{caught} !== #{partition}) throw Error('identity'); console.log('caught'); } }
    }
}
'''


class ExplicitAwaitTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=30)

    def test_chain_order_single_suspension_and_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            run = subprocess.run(['node', '--unhandled-rejections=strict', output], cwd=tmp,
                                 timeout=10, check=True, capture_output=True, text=True)
            self.assertEqual(run.stdout.splitlines(), ['lookup 7', 'get', 'tick', 'result 42', 'next', 'caught'])

    def test_invalid_await_does_not_emit(self):
        for before, after, diagnostic in [
            ('async main()', 'main()', 'async function'),
            ('.get()', '.get(1)', 'async call'),
            ('partition.lookup(name).get()', 'name', 'async call'),
            ('.get()', '.get()$', 'Postfix'),
        ]:
            with self.subTest(after=after), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(SOURCE.replace(before, after), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
