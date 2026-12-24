"""Exercise the actual delegation diagnostic guard with an observable nullable getter."""
import unittest

from test_array_signatures import BINDER
import test_guard_write

MODEL = '''package probe
class Diagnostic { public construct(visible Int code, visible Int message) {} }
class Resolution {
    public construct(visible Diagnostic? failure) {}
    visible Bool resolved => failure == null
    visible Diagnostic? diagnostic => read()
    public read() -> Diagnostic? {
        external js { console.log("read"); }
        return failure
    }
}
class Site {
    visible Site range => this
    visible Int snapshot => 1
    visible Int startTokenIndex => 2
}
class SyntaxIslandIdentity { public construct(Int snapshot, String kind, Int ordinal) {} }
class BindingDiagnostic {
    public construct(visible Int code, visible Int message, SyntaxIslandIdentity island, Site range) {}
}
'''
MAIN = '''package probe
class Main {
    public static report(Resolution resolution, Site value) -> Int {
BODY
        return 0
    }
    public static main() {
        let failure = report(Resolution(Diagnostic(40, 2)), Site())
        let success = report(Resolution(null), Site())
        external js { console.log(#{failure}, #{success}); }
    }
}
'''


class DelegationDiagnostic(unittest.TestCase):
    def test_delegation_guard(self):
        method = BINDER.read_text().split('public selectDelegation(', 1)[1]
        guard = method.split('arguments.map({ _.semanticType }), value.range\n            )\n', 1)[1]
        guard = guard.split('            let selected =', 1)[0].split('            let checked =', 1)[0]
        guard = guard.replace('throw PrimitiveContextBindingException(', 'return consume(')
        source = MAIN.replace('BODY', guard).replace('    public static main()',
            '    public static consume(BindingDiagnostic error) -> Int => error.code + error.message\n    public static main()')
        test_guard_write.GuardWrite.check(self, source, support=MODEL, expected='read\nread\n42 0\n')

    def test_repeated_lookup_is_not_guarded(self):
        source = MAIN.replace('BODY', '        if (resolution.diagnostic) return resolution.diagnostic.code')
        test_guard_write.GuardWrite.check(self, source, ('binding.unresolved-member', "Unknown member 'code'",
                                        (4, 43, 4, 69)), support=MODEL)
