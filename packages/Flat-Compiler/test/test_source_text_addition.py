"""Required String arguments built from multiple source-text expressions."""
import unittest

from test_constructor_text import STRING
from test_interpolated_constructor import PLUS
import test_structured_returns

INFO = '''package probe
class Info {
    public construct(visible String value, visible Int first, visible Int lineNumber, visible Int column) {}
    visible Info source => this
    visible Info location => this
}
'''
MAIN = '''package probe
class Main {
    public reject(String message) { external js { console.log(#{message.text}); } }
    public run(Int maxRetainedHeaderTokens, Info snapshot, Info pendingHeaderIndexes, Int tokenIndex, Info token) {
        reject(ARG)
    }
    public static main() {
        let info = Info("demo", 3, 4, 5)
        Main().run(2, info, info, 6, info)
    }
}
'''
HEADER = '''"Type-body member opening brace requires one bounded lookahead token beyond configured header capacity" +
                " (#maxRetainedHeaderTokens) in #{snapshot.source.value}: tokens #{pendingHeaderIndexes.first}..#tokenIndex" +
                " at #{token.location.lineNumber}:#{token.location.column}"'''


class SourceTextAddition(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check
    deps = dict(Info=INFO, String=STRING, PlusOperator=PLUS[1])

    def test_header(self):
        self.check(MAIN.replace('ARG', HEADER), self.deps,
                   'Type-body member opening brace requires one bounded lookahead token beyond configured '
                   'header capacity (2) in demo: tokens 3..6 at 4:5\n')

    def test_literal_pair(self):
        self.check(MAIN.replace('ARG', '"a" + "b"'), self.deps, 'ab\n')

    def test_native_operand_is_not_source_text(self):
        source = MAIN.replace('Info token)', 'Info token, native String raw)').replace('6, info)', '6, info, "raw")')
        for argument in ('"a" + raw', 'raw + "a"'):
            self.check(source.replace('ARG', argument), self.deps, error=('type.call-no-match', 5, 9, 26, 41, 47))


class NamedNullableText(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check
    deps = dict(String=STRING.replace("text", "data"), PlusOperator=PLUS[1], Git='''package probe
class Git {
    public construct(visible String cwd) {}
    public async show(String? format = null, Bool noPatch = false, Bool: silent = false) -> Int {
        let value = format ?: "none"
        external { console.log(#{cwd.data}, #{value.data}, #{noPatch}, #{silent}); }
        return 0
    }
}
''')
    source = '''package probe
class Main {
    public static async main() {
        let git = Git("work dir")
        let String subject = "%s"
        git.show(ARGS)
    }
}
'''

    def test_named_async_slots(self):
        for args, expected in [('format: "%s", noPatch: true, silent: true', '%s true true'),
                               ('format: subject, noPatch: true, silent: true', '%s true true'),
                               ('"%s", noPatch: true, silent: true', '%s true true'),
                               ('silent: true, format: "%s"', '%s false true'),
                               ('noPatch: true, silent: true', 'none true true')]:
            with self.subTest(args=args):
                self.check(self.source.replace('ARGS', args), self.deps, 'work dir ' + expected + '\n')

    def test_instance_label(self):
        self.check(self.source.replace('ARGS', '"%s", true, false'), self.deps,
                   error=('type.call-label-required', 6, 30, 35, 32, 33))
        self.check(self.source.replace('ARGS', '"%s", true'), self.deps, 'work dir %s true false\n')
        self.check(self.source.replace('ARGS', '"%s", true, silent: true'), self.deps, 'work dir %s true true\n')
        shorthand = self.source.replace('git.show(ARGS)', 'let silent = true\n        git.show("%s", true, silent)')
        self.check(shorthand, self.deps, 'work dir %s true true\n')

    def test_instance_label_overload(self):
        # The exact Bool overload requires a label; the positional nullable overload remains viable.
        methods = '''public show(Bool: silent) -> Int => 1
    public show(Bool? flag) -> Int => 2'''
        deps = dict(self.deps, Git='package probe\nclass Git { public construct(String cwd) {}\n    ' + methods + '\n}\n')
        source = self.source.replace('git.show(ARGS)', 'let result = git.show(ARGS)\n        external js { console.log(#{result}); }')
        self.check(source.replace('ARGS', 'true'), deps, '2\n')
        self.check(source.replace('ARGS', 'silent: true'), deps, '1\n')

    def test_invalid_named_inputs(self):
        for args, end, stop in [('"%s", true, false, true, silent: true', 56, 40),
                                ('"%s", format: "%s"', 37, 34),
                                ('silent: true, format: git.cwd.data', 53, 40),
                                ('format: "%s", silent: "%s"', 45, 36)]:
            with self.subTest(args=args):
                self.check(self.source.replace('ARGS', args), self.deps,
                           error=('type.call-no-match', 6, 9, end, 24, stop))

    def test_invalid_format(self):
        for first, end, stop in [('format: 1', 57, 40), ('format: git.cwd.data', 68, 44), ('pattern: "%s"', 61, 40)]:
            source = self.source.replace('ARGS', first + ', noPatch: true, silent: true')
            self.check(source, self.deps, error=('type.call-no-match', 6, 9, end, 24, stop))


TIMED = '''package probe
import flat/io/Console
import flat/time/Timer
class Main {
    public static main() {
        Timer timer = Timer().start()
        timer.stop()
        Console.writeLine("Took " + timer.duration + "ms")
    }
}
'''
TIMER = '''package flat/time
class Timer {
    visible var Long startTime
    visible var Long endTime
    visible Long duration => endTime - startTime
    public start() => this { startTime = 1 }
    public stop() => this { endTime = 8 }
}
'''
CONSOLE = '''package flat/io
class Console {
    public static writeLine(String text) { external js { console.log(#{text.text}); } }
    public static writeLine(Long num) { external js { console.log("long"); } }
}
'''
LONG = '''package flat/primitive/number
class Long {
    public static toString(var Long value) -> String {
        native var String raw
        external js { #{raw} = "[" + #{value} + "]"; }
        return String(raw)
    }
}
'''


class TimedTextAddition(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check
    deps = dict(Timer=TIMER, Console=CONSOLE, String=STRING, PlusOperator=PLUS[1])

    def test_overloaded_write(self):
        self.check(TIMED, dict(self.deps, Long=LONG), 'Took [7]ms\n')

    def test_requires_exact_scalar_contract(self):
        for deps in (self.deps, dict(self.deps, Long=LONG.replace('Long value', 'Int value'))):
            self.check(TIMED, deps, error=('type.call-no-match', 8, 9, 59, 38, 50))


class ImplicitLabels(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check
    deps = {'Other': 'package probe\nclass Other {}\n'}
    source = '''package probe
class Main {
    public static main() { Main().run() }
    public show(Bool: silent = true, Int n = 1) -> Int {
        external js { console.log(#{silent}, #{n}); }
        return n
    }
    public run() {
        BODY
    }
}
'''

    def test_missing_label(self):
        for prefix in ('', 'let x = ', 'this.', 'let x = this.'):
            for suffix in ('', ', n: 2'):
                with self.subTest(prefix=prefix, suffix=suffix):
                    body = prefix + 'show(false' + suffix + ')'
                    col = 9 + body.index('false')
                    token = 51 + (3 if prefix.startswith('let') else 0) + (2 if 'this.' in prefix else 0)
                    self.check(self.source.replace('BODY', body), self.deps,
                               error=('type.call-label-required', 9, col, col + 5, token))

    def test_label_forms(self):
        for body, expected in [('show()', 'true 1'), ('let x = show(silent: false)', 'false 1'),
                               ('show(silent: false, n: 3)', 'false 3'),
                               ('let silent = false\n        show(silent)', 'false 1'),
                               ('let silent = false\n        let x = show(silent, n: 2)', 'false 2')]:
            with self.subTest(body=body):
                self.check(self.source.replace('BODY', body), self.deps, expected + '\n')

    def test_lexical_precedence(self):
        source = self.source.replace('public run() {', '''public call(show(Bool) -> Int) -> Int { return show(false) }
    public run() {''').replace('BODY', '''let result = call((flag) => 42)
        external js { console.log(#{result}); }''')
        self.check(source, self.deps, '42\n')

    def test_static_fallback(self):
        source = self.source.replace('public run() {', '''public static show(Int count) -> Int => count
    public run() {''').replace('BODY', '''let result = show(42)
        external js { console.log(#{result}); }''')
        self.check(source, self.deps, '42\n')


class InstanceArity(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check
    deps = {'Other': 'package probe\nclass Other {}\n'}
    source = '''package probe
class Main {
    public static main() { Main().run() }
    public size() -> Int => 7
    public run() {
        BODY
    }
}
'''

    def test_extra_argument(self):
        for prefix in ('', 'let n = '):
            for owner in ('', 'this.'):
                with self.subTest(prefix=prefix, owner=owner):
                    call = owner + 'size(1)'
                    start = 9 + len(prefix)
                    token = 35 if prefix else 32
                    self.check(self.source.replace('BODY', prefix + call), self.deps,
                               error=('type.call-no-match', 6, start, start + len(call), token,
                                      token + (6 if owner else 4)))

    def test_valid_targets(self):
        body = 'let n = size(1)\n        external js { console.log(#{n}); }'
        for declaration in ('public size(Int n) -> Int => n', 'public static size(Int n) -> Int => n'):
            with self.subTest(declaration=declaration):
                source = self.source.replace('public run()', declaration + '\n    public run()')
                self.check(source.replace('BODY', body), self.deps, '1\n')
        self.check(self.source.replace('BODY', body.replace('size(1)', 'size()')), self.deps, '7\n')

    def test_local_shadow(self):
        source = self.source.replace('Main().run()', 'Main().run((n) => n + 1)').replace(
            'public run()', 'public run(size(Int) -> Int)')
        self.check(source.replace('BODY', 'let n = size(1)\n        external js { console.log(#{n}); }'),
                   self.deps, '2\n')
