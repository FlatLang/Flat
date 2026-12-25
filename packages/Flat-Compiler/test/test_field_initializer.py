"""Replay the constructor field stage with a nullable, observable initializer."""
import unittest

from test_array_signatures import BINDER
import test_guard_write

MODEL = '''package probe
class Expr { public construct(visible Int semanticType) {} }
class Field {
    public construct(visible Expr? source, visible Bool staticField = false) {}
    visible Expr? initializer => read()
    public read() -> Expr? {
        external js { console.log("read"); }
        return source
    }
    visible Int range => 1
    visible Int semanticType => 2
    visible Int name => 3
    visible Int identity => 4
}
class BoundMemberAccessExpression {
    public construct(Int range, Int type, Int receiver, Int name, Int identity) {}
}
class TypeConversions { public static classify(Int actual, Int required) -> Int => actual + required }
class BoundMemberAssignmentStatement {
    public construct(Int range, BoundMemberAccessExpression target, Expr value, Int conversion) {
        external js { console.log(#{value.semanticType}, #{conversion}); }
    }
}
'''
MAIN = '''package probe
class Main {
    public static bind(Field field, Int ordinal) {
        let receiver = 0
        let constructorFieldStatements = BoundMemberAssignmentStatement[]
BODY
    }
    public static main() {
        bind(Field(Expr(40)), 0)
        bind(Field(null), 0)
        bind(Field(Expr(1), true), 0)
        bind(Field(Expr(2)), 1)
    }
}
'''


class FieldInitializer(unittest.TestCase):
    def test_field_stage(self):
        source = BINDER.read_text().split('        var BoundConstructorDelegation? delegation', 1)[0]
        body = source.rsplit('            for (field in fields) {\n', 1)[1].rsplit('\n            }', 1)[0]
        test_guard_write.GuardWrite.check(self, MAIN.replace('BODY', body), support=MODEL,
                                         expected='read\n40 42\nread\nread\nread\n')

    def test_reread_remains_nullable(self):
        body = '''        if (field.initializer && !field.staticField) {
            let type = field.initializer.semanticType
        }'''
        test_guard_write.GuardWrite.check(self, MAIN.replace('BODY', body),
            ('binding.unresolved-member', "Unknown member 'semanticType'", (7, 24, 7, 54)), support=MODEL)
