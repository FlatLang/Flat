"""Structured constructor arguments cast the selected member, not its receiver."""
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_structured_returns

MODEL = '''package probe
class Statement {}
class PrimitiveLocalDeclarationSyntax extends Statement {}
class PrimitiveAssignmentSyntax extends Statement {}
class Other {}
class Values { public construct(visible Statement first) {} }
class Loop {
    public construct(visible PrimitiveLocalDeclarationSyntax initial, visible PrimitiveAssignmentSyntax advance) {}
}
'''
MAIN = '''package probe
class Main {
    public static read(Values initializerValues, Values advanceValues) -> Loop {
        if (initializerValues.first == null) return Loop(PrimitiveLocalDeclarationSyntax(), PrimitiveAssignmentSyntax())
        return Loop((PrimitiveLocalDeclarationSyntax)initializerValues.first, (PrimitiveAssignmentSyntax)advanceValues.first)
    }
    public static main() {
        let a = PrimitiveLocalDeclarationSyntax()
        let b = PrimitiveAssignmentSyntax()
        let loop = Main.read(Values(a), Values(b))
        let first = loop.initial
        let second = loop.advance
        external js { console.log(#{a} === #{first}, #{b} === #{second}); }
    }
}
'''


class CastMember(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check

    def test_both_arguments(self):
        self.check(MAIN, dict(Model=MODEL), 'true true\n')

    def test_chain_evaluates_receivers_once_in_source_order(self):
        source = MAIN.replace('class Main {', '''class Main {
    public static trace(Values value, Int label) -> Values {
        external js { console.log(#{label}); }
        return value
    }''').replace(')initializerValues.first', ')Main.trace(initializerValues, 1).first').replace(
            ')advanceValues.first', ')Main.trace(advanceValues, 2).first')
        self.check(source, dict(Model=MODEL), '1\n2\ntrue true\n')

    def test_missing_member_range(self):
        self.check(MAIN.replace(')initializerValues.first', ')initializerValues.missing'),
                   dict(Model=MODEL), error=('binding.unresolved-member', 5, 54, 79, 43, 46))

    def test_invalid_cast_and_explicit_grouping(self):
        for bad, origin in [('(Other)initializerValues.first', 'Statement'),
                            ('((PrimitiveLocalDeclarationSyntax)initializerValues).first', 'Values')]:
            source = MAIN.replace('(PrimitiveLocalDeclarationSyntax)initializerValues.first', bad)
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                main.write_text(source)
                model.write_text(MODEL)
                for first, second in [(main, model), (model, main)]:
                    with self.subTest(bad=bad, first=first.name):
                        out = Path(tmp, 'out.js')
                        result = subprocess.run(['node', test_structured_returns.CLI, first, second,
                                                 '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        self.assertIn('Invalid reduced cast', result.stderr + result.stdout)
                        self.assertIn(f":class:{origin}' to", result.stderr + result.stdout)
