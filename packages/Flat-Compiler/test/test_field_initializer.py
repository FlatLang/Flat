"""Replay the constructor field stage with a nullable, observable initializer."""
import re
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

    def test_data_store(self):
        source = BINDER.read_text().split('if (storage && delegationValues.isEmpty && !decision) {', 1)[1]
        body = source.split('for (field in fields) {', 1)[1].split('\n            }', 1)[0]
        main = '''package probe
class Main {
    public static bind(Field source, Parameters parameters, Storage syntax) {
        let storage = syntax
        let fields = [source]
        let receiver = 0
        let statements = BoundMemberAssignmentStatement[]
        for (field in fields) {
BODY
        }
    }
    public static main() {
        let input = Input(BoundOmittedInputExpression())
        bind(Field(BoundExpression(2)), Parameters(input), Storage(true))
        bind(Field(null), Parameters(Input(BoundExpression(4))), Storage(true))
        bind(Field(null), Parameters(input), Storage(false))
    }
}
'''
        test_guard_write.GuardWrite.check(self, main.replace('BODY', body), support=STORE,
                                         expected='read\n2 4\nread\n2 4\nread\n')

    def test_parent_entry(self):
        source = BINDER.with_name('PrimitiveInheritanceBinder.flat').read_text()
        lookup = source[source.index('        let parentEntry ='):source.index('        let parentConstructor =')]
        selection = source[source.index('        let deferred ='):source.index('        let child = PrimitiveClassBinder')]
        body = lookup + selection
        main = '''package probe
class Main {
    public static bind(Parent parent) -> Bool {
BODY
        return deferred
    }
    public static main() {
        let a = bind(Parent(Input(BoundOmittedInputExpression())))
        let b = bind(Parent(Input(null)))
        external js { console.log(#{a}, #{b}); }
    }
}
'''
        test_guard_write.GuardWrite.check(self, main.replace('BODY', body), support=STORE, expected='true false\n')


STORE = re.sub(r'\bExpr\b', 'BoundExpression', MODEL).replace(
    'visible Int semanticType) {}', 'visible Int semanticType) {} visible Int range => 1').replace(
    'Int conversion', 'Conversion conversion').replace('#{conversion}', '#{conversion.id}').replace(
    '-> Int => actual + required', '-> Conversion => Conversion(actual + required)') + '''
class Exception { public construct(String message) {} }
class Conversion { public construct(visible Int id) {} visible String conversionKind => "identity" }
class BoundOmittedInputExpression extends BoundExpression { public construct() { super(0) } }
class BoundReferenceExpression extends BoundExpression {
    public construct(Int range, Int type, Int name, Int identity) { super(type) }
}
class BoundConversionExpression extends BoundExpression {
    public construct(Int range, Int type, BoundExpression value, Conversion conversion) { super(type) }
}
class BoundInputOmittedExpression { public construct(Int range, BoundExpression value) {} }
class BoundConditionalExpression extends BoundExpression {
    public construct(Int range, Int type, BoundInputOmittedExpression test, BoundExpression yes, BoundExpression no) { super(type) }
}
class Input {
    public construct(visible BoundExpression? defaultValue) {}
    visible Int semanticType => 2
    visible Int name => 3
    visible Int identity => 4
    visible Bool initializesExistingField => true
}
class Parameters {
    public construct(visible Input item) {}
    public firstOrNull(test(Input slot) -> Bool) -> Input? => test(item) ? item : null
    public any(test(Input slot) -> Bool) -> Bool => test(item)
    public filter(test(Input slot) -> Bool) -> Bool => test(item)
}
class Storage {
    public construct(visible Bool implicitData) {}
    public parameterValues() -> Parameters => Parameters(Input(null))
}
class Parent {
    public construct(visible Input item) {}
    public functionUnits() -> Parent => this
    visible Bool constructorFunction => true
    public firstOrNull(test(Parent entry) -> Bool) -> Parent? => test(this) ? this : null
    public parameterValues() -> Parameters => Parameters(item)
}
'''
