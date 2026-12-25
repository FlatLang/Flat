"""Casts around calls retain class scope for each operand of an indexed write node."""
import unittest

import test_structured_returns

MODEL = '''package probe
class SourceRange {}
abstract data class PrimitiveExpressionSyntax { visible SourceRange range
 public abstract expressionKind() -> Int
}
data class PrimitiveArrayAccessSyntax extends PrimitiveExpressionSyntax {
 public construct(SourceRange range) { super(range) }
 override public expressionKind() => 1
}
data class PrimitiveIndexedAssignmentValueSyntax extends PrimitiveExpressionSyntax {
 public construct(SourceRange range, visible PrimitiveArrayAccessSyntax target, visible PrimitiveExpressionSyntax value) { super(range) }
 override public expressionKind() => 2
}
'''
MAIN = '''package probe
class Main {
 var Int index
 range(Int start, Int end) -> SourceRange { external js { console.log("range"); } return SourceRange() }
 parseConditional(Bool beforeSeparator = false) -> PrimitiveExpressionSyntax => PrimitiveArrayAccessSyntax(SourceRange())
 public parse() -> PrimitiveExpressionSyntax {
  var PrimitiveExpressionSyntax expression = parseConditional()
  if (expression.class.isOfType(PrimitiveArrayAccessSyntax.class)) {
   index++
   let operand = parseConditional()
   expression = (PrimitiveExpressionSyntax)PrimitiveIndexedAssignmentValueSyntax(range(0, index), (PrimitiveArrayAccessSyntax)expression, operand)
  }
  return expression
 }
 public static main() {
  let n = Main().parse().expressionKind()
  external js { console.log(#{n}); }
 }
}
'''


class CastCall(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check

    def test_implicit_range_once(self):
        self.check(MAIN, dict(Model=MODEL), 'range\n2\n')

    def test_inner_cast_without_implicit_receiver(self):
        self.check(MAIN.replace('range(0, index)', 'SourceRange()'), dict(Model=MODEL), '2\n')

    def test_target_still_requires_explicit_cast(self):
        self.check(MAIN.replace('(PrimitiveArrayAccessSyntax)expression', 'expression'),
                   dict(Model=MODEL), error=('type.call-no-match', 11, 44, 119, 86, 99))

    def test_bad_range_argument(self):
        self.check(MAIN.replace('range(0, index)', 'range(false, index)'), dict(Model=MODEL),
                   error=('binding.constructor-argument', 11, 82, 101, 88, 94))
