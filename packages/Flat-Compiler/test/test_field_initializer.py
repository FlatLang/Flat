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

    def test_optional_storage_entry(self):
        source = BINDER.with_name('PrimitiveDataConstructor.flat').read_text()
        entry = source[source.index('    static storageEntry('):source.index('    public static expand(')]
        main = '''package probe
class Main {
    static forwardsStorage(PrimitiveClassSyntax owner) -> Bool => false
ENTRY
    public static read(PrimitiveClassSyntax owner) -> Int {
        let storage = storageEntry(owner)
        if (!storage) return 0
        return storage.parameterValues()
    }
    public static main() {
        let first = PrimitiveConstructorSyntax(false)
        let second = PrimitiveConstructorSyntax(true)
        let a = read(PrimitiveClassSyntax(first, first))
        let b = read(PrimitiveClassSyntax(first, second))
        let c = read(PrimitiveClassSyntax(second, first))
        external js { console.log(#{a}, #{b}, #{c}); }
    }
}
'''
        support = '''package probe
class PrimitiveConstructorSyntax {
    public construct(visible Bool implicitData) {}
    public parameterValues() -> Int => 7
}
class PrimitiveClassSyntax {
    public construct(visible PrimitiveConstructorSyntax constructorValue, visible PrimitiveConstructorSyntax other) {}
    public constructorValues() -> PrimitiveClassSyntax => this
    public firstOrNull(test(PrimitiveConstructorSyntax entry) -> Bool) -> PrimitiveConstructorSyntax? {
        external js { console.log('lookup'); }
        return test(other) ? other : null
    }
}
'''
        test_guard_write.GuardWrite.check(self, main.replace('ENTRY', entry), support=support,
                                         expected='lookup\nlookup\n0 7 7\n')

    def test_parent_call_snapshot(self):
        source = BINDER.read_text()
        declaration = source[source.index('        var BoundParentConstructorCall? parentCall'):].splitlines()[0]
        start = source.index('        let parent = boundParent')
        branch = source[start:source.index('        return BoundFunctionUnit(', start)]
        main = '''package probe
class Main {
    public static bind(Parent? boundParent, BoundParentConstructorCall? call, Syntax syntax, Inputs parameters) {
DECLARATION
        parentCall = call
BRANCH
    }
    public static main() {
        let parent = Parent()
        let call = BoundParentConstructorCall(7)
        let syntax = Syntax()
        let parameters = Inputs()
        bind(null, call, syntax, parameters)
        bind(parent, null, syntax, parameters)
        bind(parent, call, syntax, parameters)
    }
}
'''
        support = '''package probe
class Parent {}
class Syntax {
    visible Bool implicitData => true
    visible Bool isNotEmpty => true
    public parentArgumentValues() -> Syntax {
        external js { console.log('arguments'); }
        return this
    }
    public parameterValues() -> Inputs => Inputs()
}
class BoundParentConstructorCall {
    public construct(visible Int target) {}
    public parameterSlots() -> Slots {
        external js { console.log('slots'); }
        return Slots()
    }
}
class Slots {
    visible Int count => 1
    this[Int key] -> Int { get { return 1 } }
}
class PrimitiveInheritanceBinder {
    public static selectedParentEntry(Parent parent, Int target) -> Syntax {
        external js { console.log(#{target}); }
        return Syntax()
    }
}
class BoundOmittedInputExpression { public construct(visible Int range, Int type) {} }
class BoundFunctionParameter {
    public construct(visible Int name, visible Int identity, visible Int semanticType,
        visible BoundOmittedInputExpression? defaultValue, visible Bool externalParameterName, visible Bool lazyParameter) {}
    visible Int range => 11
}
class Inputs {
    this[Int key] -> BoundFunctionParameter {
        get { return BoundFunctionParameter(key, 2, 3, key == 1 ? BoundOmittedInputExpression(9, 3) : null, false, false) }
        set { external js { console.log(#{key}, #{value.identity}); } }
    }
}
'''
        source = main.replace('DECLARATION', declaration).replace('BRANCH', branch)
        test_guard_write.GuardWrite.check(self, source, support=support, expected='arguments\n7\nslots\n0 2\n')
        mutable = source.replace('let resolvedCall = parentCall', 'var resolvedCall = parentCall')
        test_guard_write.GuardWrite.check(self, mutable, ('binding.unresolved-member', "Unknown member 'target'",
                                                        (9, 83, 9, 102), (67, 70)), support=support)

    def test_parent_entry(self):
        source = BINDER.with_name('PrimitiveInheritanceBinder.flat').read_text()
        lookup = source[source.index('        let parentEntry ='):source.index('        let parentConstructor =')]
        selection = source[source.index('    public static selectedParentEntry('):source.index('    constructorSignature(')]
        main = '''package probe
class Main {
SELECTION
    public static bind(BoundTypeUnit parent, CallableSignature target) -> Int {
LOOKUP
        let selected = selectedParentEntry(parent, target)
        return parentEntry.identity.value * 10 + selected.identity.value
    }
    public static main() {
        let parent = BoundTypeUnit(BoundFunctionUnit(Identity(1)), BoundFunctionUnit(Identity(2)))
        let a = bind(parent, CallableSignature(Identity(2)))
        let b = bind(parent, CallableSignature(Identity(1)))
        external js { console.log(#{a}, #{b}); }
    }
}
'''
        support = '''package probe
class Exception { public construct(String message) {} }
class Identity { public construct(visible Int value) {} visible Identity declaration => this }
class CallableSignature { public construct(visible Identity identity) {} }
class BoundFunctionUnit { public construct(visible Identity identity) {} visible Bool constructorFunction => true }
class BoundTypeUnit {
    public construct(visible BoundFunctionUnit first, visible BoundFunctionUnit second) {}
    public functionUnits() -> BoundTypeUnit => this
    public firstOrNull(test(BoundFunctionUnit entry) -> Bool) -> BoundFunctionUnit? {
        if (test(first)) return first
        return test(second) ? second : null
    }
}
'''
        test_guard_write.GuardWrite.check(self, main.replace('LOOKUP', lookup).replace('SELECTION', selection),
                                         support=support, expected='12 11\n')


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
'''
