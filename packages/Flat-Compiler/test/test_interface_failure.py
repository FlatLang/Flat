"""Compile the binder's diagnostic calls with declared text and optional source sites."""
import re
import unittest

from test_array_signatures import BINDER
from test_constructor_text import STRING
from test_interpolated_constructor import PLUS
import test_guard_write

MODEL = '''package probe
class SourceRange { public construct(visible Int snapshot, visible Int startTokenIndex) {} }
class Member { public construct(visible String name) {} }
class Syntax { public construct(visible String name, visible SourceRange range) {} }
class SyntaxIslandIdentity {
    public construct(visible Int snapshot, visible String kind, visible Int ordinal) {}
}
class BindingDiagnostic {
    public construct(String code, String message, SyntaxIslandIdentity work, SourceRange site) {
        external js { console.log(#{code.text}, #{message.text}, #{work.snapshot}, #{work.kind.text}, #{work.ordinal}, #{site.startTokenIndex}); }
    }
}
class Exception { public construct(String message) { external js { console.log(#{message.text}); } } }
class PrimitiveContextBindingException extends Exception {
    public construct(BindingDiagnostic diagnostic) { super("context") }
}
'''
MAIN = '''package probe
class Main {
HELPER
    RECEIVERrun(Member member, Syntax syntax, SourceRange? implementationRange, native String raw) {
        let range = syntax.range
        let name = member.name
        throw CALL
    }
    public static main() {
        let site = SourceRange(23, 17)
        try { OWNER.run(Member("slot"), Syntax("slot", site), SITE, "raw") } catch (Exception e) {}
    }
}
'''


class InterfaceFailure(unittest.TestCase):
    check = test_guard_write.GuardWrite.check

    def setUp(self):
        source = BINDER.read_text()
        start = source.index('    static interfaceFailure(')
        helper = source[start:source.index('\n    }', start) + 6]
        self.main = MAIN.replace('HELPER', helper)
        self.calls = re.findall(r'throw ((?:PrimitiveClassBinder\.)?interfaceFailure\("[^"]+",\s*"[^"]+", \w+(?:\.range)?\))', source)
        self.assertEqual(len(self.calls), 7)

    def replay(self, call, expected, static=False, site='site', error=None):
        main = self.main.replace('RECEIVER', 'static ' if static else '').replace('OWNER', 'Main' if static else 'Main()')
        main = main.replace('SITE', site).replace('CALL', call.replace('PrimitiveClassBinder.', 'Main.'))
        self.check(main, error, support=MODEL, extra=[('String.flat', STRING), PLUS], expected=expected)

    def test_diagnostics(self):
        for i, (call, expected) in enumerate(zip(self.calls, [
            "binding.ambiguous-member Conflicting applications of 'slot'",
            "type.interface-visibility Missing visible property 'slot'",
            "type.interface-result Invalid interface result for 'slot'",
            "type.interface-ambiguous Ambiguous interface slot for 'slot'",
            "type.interface-signature Incompatible inherited signature for 'slot'",
            "type.interface-result Invalid interface result for 'slot'",
            "type.interface-ambiguous Ambiguous interface slot for 'slot'",
        ])):
            with self.subTest(call=call):
                self.replay(call, expected + ' 23 interface-method 17 17\ncontext\n', static=i >= 4)
        self.replay(self.calls[-1], "Ambiguous interface slot for 'slot'\n", static=True, site='null')

    def test_required_inputs(self):
        for args, end in [('raw, member.name, range', 61), ('name, raw, range', 54), ('name, name, member', 56)]:
            with self.subTest(args=args):
                self.replay(f'Main.interfaceFailure({args})', None,
                            error=('type.call-no-match', "No overload of 'interfaceFailure'", (12, 15, 12, end)))
