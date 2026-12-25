"""Compile the switch marker declaration and range assignment in both source orders."""
import unittest

import test_structured_returns

PARSER = test_structured_returns.PACKAGE.parent / 'Flat-Parser/src/flat/parser/flat/PrimitiveControlStatementParser.flat'
MODEL = '''package probe
class SourceRange { public construct(visible Int start, visible Int end) {} }
class Arm { public construct(visible Bool fallsThrough, visible SourceRange? marker) {} }
'''
MAIN = '''package probe
class Main {
    public range(Int start, Int end) -> SourceRange => SourceRange(start, end)
    public parse(Bool present, Int index) -> Arm {
        DECLARATION
        if (present) {
            ASSIGNMENT
        }
        return Arm(marker != null, marker)
    }
    public static main() {
        let parser = Main()
        let arm = parser.parse(true, 27)
        let marker = arm.marker
        if (marker != null) {
            let start = marker.start
            let end = marker.end
            let falls = arm.fallsThrough
            let other = parser.parse(false, 30)
            let absent = other.marker == null
            let implicit = other.fallsThrough
            external js { console.log(#{start}, #{end}, #{falls}, #{absent}, #{implicit}); }
        }
    }
}
'''


class FallthroughMarker(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check

    def test_marker(self):
        lines = PARSER.read_text().splitlines()
        declaration, = [line.strip() for line in lines if line.endswith(' marker = null')]
        assignment, = [line.strip() for line in lines if line.strip().startswith('marker = range(')]
        source = MAIN.replace('DECLARATION', declaration).replace('ASSIGNMENT', assignment)
        self.check(source, dict(Model=MODEL), '27 28 true true false\n')
