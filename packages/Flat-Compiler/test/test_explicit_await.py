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

    def test_statement_after_initializer_awaits_once_and_propagates(self):
        main = '''package probe
class Main {
    public static async main() {
        let worker = Worker()
        await worker.run()
        external js { console.log('done'); }
    }
}
'''
        worker = '''package probe
class Worker {
    public async run() {
        let code = 42
        await execute(code)
        external js { console.log('checked'); }
    }
    async execute(Int code) {
        external js { await Promise.resolve(); console.log('execute', #{code}); if (#{code} !== 42) throw Error('assertion failed'); }
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp, 'Main.flat'), Path(tmp, 'Worker.flat')
            a.write_text(main)
            for value in (42, 41):
                b.write_text(worker.replace('code = 42', f'code = {value}'))
                for first, last in ((a, b), (b, a)):
                    with self.subTest(value=value, first=first.name):
                        out = Path(tmp, f'{first.stem}-{value}.js')
                        result = subprocess.run(['node', CLI, first, last, '-target', 'es6', '-main',
                                                 'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                                text=True, timeout=60)
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        run = subprocess.run(['node', '--unhandled-rejections=strict', out], cwd=tmp,
                                             timeout=10, capture_output=True, text=True)
                        if value == 42:
                            self.assertEqual(run.returncode, 0, run.stderr)
                            self.assertEqual(run.stdout.splitlines(), ['execute 42', 'checked', 'done'])
                        else:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertEqual(run.stdout.splitlines(), ['execute 41'])
                            self.assertIn('assertion failed', run.stderr)

    def test_callback_await_scope_and_execution(self):
        item = '''package probe
class Item {
    public store(async action() -> Int) {
        external js { console.log('store'); globalThis.action = #{action}; }
    }
    public async read() -> Int {
        external js { console.log('read'); await Promise.resolve(); }
        return 7
    }
    public read(Int n) -> Int => n
    public async fail() -> Int { throw this }
}
'''
        main = '''package probe
class Main {
    public static make() -> Item {
        let it = Item()
        external js { globalThis.original = #{it}; console.log('make'); }
        return it
    }
    public static main() {
        STORE
        external js {
            console.log(#{result} === globalThis.original);
            globalThis.action().then(x => console.log(x), e => console.log(e === globalThis.original));
        }
    }
}
'''
        for cascade in (False, True):
            store = 'let result = make():store(BLOCK)' if cascade else 'let result = make()\n        result.store(BLOCK)'
            for case, block, expected in [
                ('explicit', 'async { return await Item().read() }', 'read 7'),
                ('implicit', 'async { return Item().read() }', 'read 7'),
                ('rejection', 'async { return await captured.fail() }', 'true'),
                ('sync overload', 'async { return await Item().read(1) }', None),
                ('conflict', 'async { return await Item().read()$ }', None),
                ('sync callback', '{ return await Item().read() }', None),
            ]:
                source = main.replace('STORE', store.replace('BLOCK', block))
                worker = item
                if case == 'rejection':
                    source = source.replace('let result = make()', 'let captured = make()\n        let result = captured')
                if case == 'sync callback':
                    source = source.replace('static main()', 'static async main()')
                    worker = item.replace('async action()', 'action()')
                for reverse in (False, True):
                    with self.subTest(cascade=cascade, case=case, reverse=reverse), tempfile.TemporaryDirectory() as tmp:
                        files = [Path(tmp, 'Main.flat'), Path(tmp, 'Item.flat')]
                        files[0].write_text(source)
                        files[1].write_text(worker)
                        if reverse:
                            files.reverse()
                        out = Path(tmp, 'main.js')
                        result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = result.stdout + result.stderr
                        if expected is None:
                            self.assertNotEqual(result.returncode, 0, log)
                            self.assertRegex(log, r'type\.call-no-match|semantic\.invalid-await|Postfix')
                            self.assertFalse(out.exists())
                            continue
                        self.assertEqual(result.returncode, 0, log)
                        subprocess.run(['node', '--check', out], check=True, timeout=10)
                        output = subprocess.check_output(['node', '--unhandled-rejections=strict', out],
                                                         cwd=tmp, text=True, timeout=10)
                        self.assertEqual(output.split(), ['make', 'store', 'true', *expected.split()])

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
