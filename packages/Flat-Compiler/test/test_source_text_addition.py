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
