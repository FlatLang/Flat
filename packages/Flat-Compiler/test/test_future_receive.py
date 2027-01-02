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
    def check_orders(self, main=MAIN, future=FUTURE, error=None, expected=None):
        diagnostic = None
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
                        self.assertFalse(out.with_suffix('.js.flat-incremental.json').exists())
                        self.assertTrue(batch['complete'] and batch['cleanupSettled'], batch)
                        self.assertEqual(batch['diagnosticCount'], 1)
                        record, = batch['records']
                        self.assertEqual(record['code'], error, batch)
                        self.assertEqual(Path(record['source']).resolve(), paths[0].resolve())
                        if diagnostic is not None:
                            self.assertEqual(record, diagnostic)
                        diagnostic = record
                        continue
                    self.assertEqual(run.returncode, 0, (run.stdout + run.stderr)[-1500:])
                    result = subprocess.run(['node', '--unhandled-rejections=strict', out], cwd=tmp,
                                            check=True, capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.stdout.splitlines(), expected or ['receive', 'get', 'tick'] * 2 + ['receive', '42 42 true'])

    def test_callback_scope_self_host(self):
        from test_array_signatures import BINDER
        from test_structured_returns import StructuredReturns

        source = BINDER.with_name('PrimitiveExpressionBinder.flat').read_text()
        call = source.index('return PrimitiveClassBinder.implicitFutureResult(')
        start = source.rindex('\n            )\n', 0, call)
        body = source[start:source.index('\n        }', call)].split(')\n', 1)[1]
        self.assertIn('PrimitiveClassBinder.implicitFutureResult(', body)
        model = '''package probe
class FunctionSemanticType { public construct(visible Bool asyncFunction) {} }
class Member { public construct(visible Bool chainNavigation) {} }
class PrimitiveClassBinder {
    public static implicitFutureResult(Member value, Int producer, Int context, Int callables, Int hierarchy, Bool scope) -> Int {
        return scope ? 7 : 3
    }
}
'''
        main = '''package probe
class Binder {
    var FunctionSemanticType? expressionCallback
    public construct(FunctionSemanticType? contract) { expressionCallback = contract }
    public clear() -> Int { expressionCallback = null; return 0 }
    public check(Member value) -> Int {
        let producer = 1
        let currentDeclarationContext = 0
        let callables = 0
        let currentHierarchy = 0
BODY
    }
}
class Main {
    public static main() {
        let value = Member(false)
        let absent = Binder(null).check(value)
        let sync = Binder(FunctionSemanticType(false)).check(value)
        let active = Binder(FunctionSemanticType(true))
        let chain = active.check(Member(true))
        let result = active.check(value)
        external js { console.log(#{absent}, #{sync}, #{chain}, #{result}); }
    }
}
'''
        StructuredReturns.check(self, main.replace('BODY', body), dict(Model=model), '1 3 1 7\n')
        # A preceding argument can invalidate a guard on the mutable field itself.
        invalid = '''            if (!expressionCallback || value.chainNavigation) return producer
            return PrimitiveClassBinder.implicitFutureResult(value, producer, currentDeclarationContext,
                callables, clear(), expressionCallback.asyncFunction)'''
        StructuredReturns.check(self, main.replace('BODY', invalid), dict(Model=model),
                                error=('binding.unresolved-member', 13, 37, 69, 88, 91))

    def test_nested_guarded_limit(self):
        source = """package probe
import flat/future/Future
class Result { public construct(visible Int n) {} }
class Channel<T> {
    public send(T value) -> Future<Result> {
        external js { console.log('send', #{value}); }
        return Future<Result>(Result(42))
    }
}
class Batch<E> {
    public construct(visible E item) {}
    public copy() -> Batch<E> { external js { console.log('copy'); } return this }
    public async mapParallel<Out>(async mapFunc(E x, Int i, Batch<E> batch) -> Out, Int maxParallel = -1, async after(Int count) = {}) -> Out {
        external js { console.log('limit', #{maxParallel}); }
        return mapFunc(item, 0, this)
    }
}
class Topic<T> {
    public construct(visible Batch<Channel<T>> subscribers, visible Int limit) {}
    bound() -> Int { external js { console.log('bound'); } return limit }
    static choose(Result access, Int n) -> Int => n
    public async publish(T value, Result? access) -> Int {
        if (!access) return 0
        let result = subscribers.mapParallel({ _.send(value) }, maxParallel: choose(access, bound()))
        return result.n
    }
}
class Main { public static async main() {
    let result = Topic<Int>(Batch<Channel<Int>>(Channel<Int>()), 2).publish(7, Result(1))
    external js { console.log(#{result}); }
} }
"""
        for label in ('maxParallel: ', ''):
            self.check_orders(source.replace('maxParallel: ', label), expected=['bound', 'limit 2', 'send 7', 'get', 'tick', '42'])
        self.check_orders(source.replace('subscribers.mapParallel', 'subscribers.copy().mapParallel'), error='type.call-no-match')

    def test_static_callback_scope_self_host(self):
        from test_array_signatures import BINDER
        from test_structured_returns import StructuredReturns

        source = BINDER.with_name('PrimitiveExpressionBinder.flat').read_text()
        call = source.index('return PrimitiveClassBinder.staticCallResult(')
        start = source.rindex('sourceTextOnly: true)', 0, call)
        body = source[source.index('\n', start):source.index('\n                        }', call)]
        model = '''package probe
class FunctionSemanticType { public construct(visible Bool asyncFunction) {} }
class PrimitiveClassBinder {
    public static staticCallResult(Int value, Int selected, Int context, Int callables, Int hierarchy, Bool scope) -> Int {
        return scope ? 7 : 3
    }
}
'''
        main = '''package probe
class Binder {
    var FunctionSemanticType? expressionCallback
    public construct(FunctionSemanticType? contract) { expressionCallback = contract }
    public check(Int value, Int selected, Int context, Int callables, Int currentHierarchy) -> Int {BODY
    }
}
class Main {
    public static main() {
        let absent = Binder(null).check(0, 1, 2, 3, 4)
        let sync = Binder(FunctionSemanticType(false)).check(0, 1, 2, 3, 4)
        let active = Binder(FunctionSemanticType(true)).check(0, 1, 2, 3, 4)
        external js { console.log(#{absent}, #{sync}, #{active}); }
    }
}
'''
        StructuredReturns.check(self, main.replace('BODY', body), dict(Model=model), '3 3 7\n')

    def test_named_limit_before_callback_default(self):
        source = """package probe
import flat/future/Future
class Result { public construct(visible Int n) {} }
class Channel<T> {
    public send(T value) -> Future<Result> {
        external js { console.log('send', #{value}); }
        return Future<Result>(Result(42))
    }
}
class Batch<E> {
    public construct(visible E item) {}
    public copy() -> Batch<E> { external js { console.log('copy'); } return this }
    public async mapParallel<Out>(async mapFunc(E x, Int i, Batch<E> batch) -> Out, Int maxParallel = -1, async after(Int count) = {}) -> Out {
        external js { console.log('limit', #{maxParallel}); }
        return mapFunc(item, 0, this)
    }
}
class Topic<T> {
    public construct(visible Batch<Channel<T>> subscribers, visible Int limit) {}
    bound() -> Int { external js { console.log('bound'); } return limit }
    public async publish(T value) -> Int {
        let result = subscribers.copy().mapParallel({ _.send(value) }, maxParallel: bound())
        return result.n
    }
}
class Main { public static async main() {
    let result = Topic<Int>(Batch<Channel<Int>>(Channel<Int>()), 2).publish(7)
    external js { console.log(#{result}); }
} }
"""
        trace = ['copy', 'bound', 'limit 2', 'send 7', 'get', 'tick', '42']
        inherited = source.replace('class Topic<T>', """class Items<E> extends Batch<E> {
    public construct(E item) { super(item) }
    public snapshot() -> Items<E> { external js { console.log('copy'); } return this }
}
class Topic<T>""").replace('Batch<Channel', 'Items<Channel').replace('subscribers.copy()', 'subscribers.snapshot()')
        self.check_orders(inherited, expected=trace)
        self.check_orders(source, expected=trace)
        self.check_orders(source.replace('maxParallel: ', ''), expected=trace)
        self.check_orders(source.replace('maxParallel: bound()', 'maxParallel: false'), error='type.call-no-match')
        self.check_orders(source.replace('maxParallel: bound()', 'missing: bound()'), error='type.call-no-match')
        self.check_orders(source.replace('maxParallel: bound()', 'maxParallel: bound(), maxParallel: bound()'),
                          error='invalid-expression-syntax')
        self.check_orders(source.replace('maxParallel: bound()', 'maxParallel: bound(), missing: 1, unknown: 2'),
                          error='type.call-no-match')
        required = source.replace('maxParallel = -1', 'maxParallel').replace('after(Int count) = {}', 'after(Int count)')
        self.check_orders(required, error='type.call-no-match')
        self.check_orders(source.replace('return mapFunc', 'after(1)\n        return mapFunc'), expected=trace)

    def test_opaque_completion_field(self):
        source = """package probe
class Main {
    public construct(private Signal<Bool> pending) {}
    public emit() { external js { if (!#{pending.completed}) { #{pending.completed} = true; #{pending.resolveFunc}(); } } }
    public static main() {
        let signal = Signal<Bool>()
        let op = Main(signal)
        op.emit()
        op.emit()
        external js { console.log(typeof #{signal.completed}, #{signal.completed}); }
    }
}
"""
        signal = """package probe
class Signal<T> {
    visible var Bool completed
    visible native var Object resolveFunc
    public construct() { external js { #{resolveFunc} = () => console.log('resolve'); } }
}
"""
        self.check_orders(source, signal, expected=['resolve', 'boolean true'])
        self.check_orders(source, signal.replace('visible native', 'native'), error='binding.inaccessible-field')
        self.check_orders(source, signal.replace('visible var Bool', 'var Bool'), error='binding.inaccessible-field')

    def test_required_executor_result(self):
        directory = CLI.parents[3] / 'Event-Stream/src/flat/eventstream'
        tests = (directory / 'Executor_Test.flat').read_text()
        source = '''package probe
class ExecutorTaskResult {}
class Exception { public construct(String message) {} }
class Main {
HELPER
    public static async required(ControlledExecutor executor) -> ExecutorTaskResult {
        return CALL
    }
    public static async main() {
        let item = ExecutorTaskResult()
        let queue = ControlledExecutor(item)
        let result = required(queue)
        external js { console.log(#{result} === #{item}); }
        try {
            required(ControlledExecutor(null))
        } catch (Exception error) {
            external js { console.log('absent'); }
        }
    }
}
'''
        queue = '''package probe
class ControlledExecutor {
    public construct(visible ExecutorTaskResult? item) {}
    public async runNext() -> ExecutorTaskResult? => null {
        external js { console.log('next'); }
        return item
    }
}
'''
        unchecked = source.replace('HELPER', '').replace('CALL', 'executor.runNext()')
        self.check_orders(unchecked, queue, error='type.return')
        start = tests.index('    static requireResult(')
        helper = tests[start:tests.index('\n    }', start) + 6]
        call = tests.split('Future.from<ExecutorTaskResult>(async { return ', 1)[1].split(' })$', 1)[0]
        self.check_orders(source.replace('HELPER', helper).replace('CALL', call), queue,
                          expected=['next', 'true', 'next', 'absent'])

    def test_executor_absence(self):
        directory = CLI.parents[3] / 'Event-Stream/src/flat/eventstream'
        pending = (directory / 'PendingExecutorTask.flat').read_text()
        controlled = (directory / 'ControlledExecutor.flat').read_text()
        # Keep both real early returns and the forwarding call; model the queue with one slot.
        run = pending[pending.index('    public async run()'):pending.index('        var ExecutorTaskResult result')]
        next_task = controlled[controlled.index('    public async runNext()'):controlled.index('    public async runAll()')]
        drain = controlled[controlled.index('let results = ExecutorTaskResult[]') + len('let results = ExecutorTaskResult[]'):controlled.index('        return results')]
        source = '''package probe
class ExecutorTaskResult {}
class Results {
    public add(ExecutorTaskResult result) { external js { console.log('added', #{result} != null); } }
}
class PendingExecutorTask {
    public construct(visible Handle future) {}
RUN
        external js { console.log('executed'); }
        return ExecutorTaskResult()
    }
}
class Queue {
    public construct(visible var Bool isEmpty, visible PendingExecutorTask task) {}
    public remove(Int index) -> PendingExecutorTask { isEmpty = true; return task }
}
class Main {
    public construct(visible Queue tasks) {}
NEXT
    public async drain() {
        let results = Results()
DRAIN
    }
    public static async main() {
        let cancelled = PendingExecutorTask(Handle(true))
        let ready = PendingExecutorTask(Handle(false))
        let empty = Main(Queue(true, ready)).runNext()
        let skipped = Main(Queue(false, cancelled)).runNext()
        let ran = Main(Queue(false, ready)).runNext()
        Main(Queue(false, ready)).drain()
        external js { console.log(#{empty} === null, #{skipped} === null, #{ran} != null); }
    }
}
'''.replace('RUN', run).replace('NEXT', next_task).replace('DRAIN', drain)
        handle = 'package probe\nclass Handle { public construct(visible Bool cancelled) {} }\n'
        self.check_orders(source, handle, expected=['executed', 'executed', 'added true', 'true true true'])

    def test_task_mapper_snapshot(self):
        directory = Path(__file__).resolve().parents[2] / 'Event-Stream/src/flat/eventstream'
        target = directory / 'ConcurrentMapTask.js.flat'
        task = target.read_text()
        execute = task.split('async execute() -> Out {', 1)[1].split('\n    }', 1)[0]
        source = '''package probe
import flat/future/Future
class Item {}
class Array<E> {
    var E stored
    visible E first => stored
    public add(E value) { stored = value }
}
class Task<In, Out> {
    visible Future<Out> mappingFuture
    public construct(visible In input, visible Array<mapFunc(In) -> Future<Out>> mapFuncs) {}
    public async execute() -> Out {BODY
    }
}
class Main {
    public static async main() {
        let item = Item()
        let pending = Future<Item>(item)
        let funcs = Array<mapFunc(Item) -> Future<Item>>()
        funcs.add((Item x) => pending)
        let task = Task<Item, Item>(item, funcs)
        let value = task.execute()
        external js { console.log(#{value} === #{item}, #{task.mappingFuture} === #{pending}); }
    }
}
'''.replace('BODY', execute)
        self.check_orders(source, expected=['get', 'tick', 'true true'])

    def test_pending_receive_lifetime(self):
        operation = (CLI.parents[3] / 'Event-Stream/src/flat/eventstream/ConcurrentMapOperation.flat').read_text()
        field = next(line for line in operation.splitlines() if line.endswith(' currentReceive'))
        dispatch = operation.split('if (cancelled) return\n\n', 1)[1].split('if (received.received)', 1)[0]
        cancel = operation.split('cancelled = true\n', 1)[1].split('activeTasks.copy()', 1)[0]
        source = '''package probe
import flat/future/Future
class ChannelReceiveResult<T> { public construct(visible T value) {} }
class Flow<T> {
    public construct(visible Future<ChannelReceiveResult<T>> pending) {}
    public receive() -> Future<ChannelReceiveResult<T>> => pending
}
class Operation<In> {
FIELD
    public construct(visible Flow<In> input) {}
    public cancel() {
CANCEL
    }
    public async read() -> In {
DISPATCH
        return received.value
    }
}
class Main { public static async main() {
    let pending = Future<ChannelReceiveResult<Int>>(ChannelReceiveResult<Int>(42))
    let operation = Operation<Int>(Flow<Int>(pending))
    operation.cancel()
    let value = operation.read()
    operation.cancel()
    external js { console.log(#{value}); }
} }
'''.replace('FIELD', field).replace('CANCEL', cancel).replace('DISPATCH', dispatch)
        future = FUTURE.replace('public async get()', "public cancel() { external js { console.log('cancel'); } }\n    public async get()")
        self.check_orders(source, future, expected=['get', 'tick', '42'])
        self.check_orders(source.replace('>>? currentReceive', '>> currentReceive'), future,
                          error='binding.field-assignment-type')

    def test_callback_receive(self):
        future = FUTURE.replace('    public async get()', '''    public same() -> Future<T> { external js { console.log('same'); } return this }
    public async get()''')
        template = '''package probe
import flat/future/Future
class Item {
    public arg() -> Int { external js { console.log('arg'); } return 7 }
    public produce(Int n) -> Future<Item> {
        external js { console.log('produce', #{n}); }
        return Future<Item>(this)
    }
    public store(INNERaction()RESULT) { external js { console.log('store'); globalThis.action = #{action}; } }
}
class Main {
    public static OUTERmain() {
        let source = Item()
        let held = Future<Item>(source)
        STORE
        external js { Promise.resolve(globalThis.action()).then(x => console.log(x === #{source})); }
    }
}
'''
        produce = 'source.produce(source.arg())'
        once = ['store', 'arg', 'produce 7']
        for sync, body, result, output in [
            (False, produce, ' -> Item', once + ['get', 'tick', 'true']),
            (False, 'return ' + produce, ' -> Item', once + ['get', 'tick', 'true']),
            (False, produce, '', once + ['get', 'tick', 'false']),
            (True, produce, '', None),
            (True, 'return ' + produce, ' -> Item', None),
            (False, produce, ' -> Future<Item>', None),
            (True, produce + '$', ' -> Future<Item>', once + ['false']),
            (False, produce + '$', ' -> Future<Item>', once + ['false']),
            (True, 'held.same()', ' -> Future<Item>', ['store', 'same', 'false']),
        ]:
            inner, outer = ('', 'async ') if sync else ('async ', '')
            for prefix in ('source.store', 'let original = source:store'):
                with self.subTest(sync=sync, body=body, result=result, prefix=prefix):
                    store = f'{prefix}({inner}{{ {body} }})'
                    source = template.replace('STORE', store).replace('RESULT', result)
                    self.check_orders(source.replace('INNER', inner).replace('OUTER', outer), future,
                                      error=None if output else 'type.call-no-match', expected=output)

    def test_static_callback_producers(self):
        source = '''package probe
import flat/future/Future
class Factory {
    public static async later() {
        external js { console.log('start'); await Promise.resolve(); console.log('finish'); }
    }
    public static pending() -> Future<Int> {
        external js { console.log('produce'); }
        return Future<Int>(42)
    }
}
class Main {
    public static invoke(action()) { action() }
    public static async waitFor(async action()) { action() }
    public static async main() {
        CALLS
    }
}
'''
        self.check_orders(source.replace('CALLS', 'Main.invoke({ Factory.pending() })'),
                          error='semantic.invalid-await')
        for prefix, suffix in [('', ''), ('Main.invoke({ ', ' })')]:
            with self.subTest(prefix=prefix):
                calls = [prefix + 'Factory.later()$' + suffix, prefix + 'Factory.pending()$' + suffix,
                         'Main.waitFor(async { Factory.later() })' if prefix else 'Factory.later()',
                         'Main.waitFor(async { Factory.pending() })' if prefix else 'Factory.pending()']
                self.check_orders(source.replace('CALLS', '\n        '.join(calls)), expected=[
                    'start', 'produce', 'start', 'finish', 'finish', 'produce', 'get', 'tick'])

    def test_applied_signal_wait(self):
        source = """package probe
import flat/future/Future
class Stream {
    public waitFor<T>(String name) -> Future<T> {
        external js { console.log('listen'); }
        return Future<T>(null)
    }
    public async collect(String name) {
        waitFor<Object?>(name)
        external js { console.log('returned'); }
    }
}
class Main { public static async main() { Stream().collect("done") } }
"""
        self.check_orders(source, expected=['listen', 'get', 'tick', 'returned'])
        self.check_orders(source.replace('async collect', 'collect'), error='semantic.invalid-await')
        self.check_orders(source.replace('waitFor<Object?>', 'waitFor'), error='type.call-no-match')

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
