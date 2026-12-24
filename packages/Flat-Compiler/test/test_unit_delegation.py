"""Compile the unit writer's delegation branch against observable argument results."""
import unittest

import test_native_scope as harness

MODEL = '''package probe
class Result { public construct(visible Int code, visible Bool emitted = true) {} }
class Edge {
    public construct(visible Result result, visible Int target) {}
    public argumentValues() -> Result { return result }
}
class FunctionUnit { public construct(visible Edge? constructorDelegation = null) {} }
class Renderer {
    public emitArguments(Result result) -> Result { return result }
    public render(FunctionUnit functionUnit) -> Result {
BODY
        return Result(arguments.code + target)
    }
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let writer = Renderer()
        let absent = writer.render(FunctionUnit())
        let present = writer.render(FunctionUnit(Edge(Result(40), 2)))
        let failure = Result(-1, false)
        let forwarded = writer.render(FunctionUnit(Edge(failure, 2)))
        external { console.log(#{absent.code}, #{present.code}, #{forwarded} === #{failure}); }
    }
}
'''


class UnitDelegation(unittest.TestCase):
    check = harness.NativeScope.check

    def test_delegation(self):
        source = harness.WRITER.with_name('Es6UnitOrchestrator.flat').read_text()
        branch = source.split('    emitConstructorDelegation(', 1)[1].split('-> Es6CodeResult {', 1)[1]
        branch = branch.split('return Es6CodeResult(code: arguments.setup', 1)[0]
        branch = branch.replace('Es6CodeResult(code: "")', 'Result(0)').replace('statements.expressions.', '')
        branch = branch.replace('Es6NameMangler.mangle(', '(').replace('.target.identity.declaration.value', '.target')
        self.check(MODEL.replace('BODY', branch), '0 42 true\n', main_source=MAIN)
        for bad, diagnostic in [('functionUnit.constructorDelegation.argumentValues()', "No overload of 'argumentValues'"),
                                ('Result(functionUnit.constructorDelegation.target)', "binding.unresolved-member: Unknown member 'target'")]:
            self.check(MODEL.replace('BODY', 'return ' + bad).replace('return Result(arguments.code + target)', ''),
                       None, diagnostic, main_source=MAIN)

    def test_parent_arguments(self):
        source = harness.WRITER.with_name('Es6UnitOrchestrator.flat').read_text()
        branch = source.split('var String parentSetup = ""', 1)[1].split('let factory =', 1)[0]
        branch = branch.split('let parent = typeUnit.parentType', 1)[0]
        branch = branch.replace('statements.expressions.', '').replace('emitted.requireCode()', 'emitted.code')
        branch = branch.replace('parentSetup = emitted.setup', 'return Result(parentArguments)')
        model = MODEL.replace('constructorDelegation', 'parentConstructorCall').replace(
            'public argumentValues()', 'public parameterSlots() -> Int { return target }\n    public argumentValues()').replace(
            'emitArguments(Result result) -> Result { return result }',
            'emitArguments(Result result, Int slot) -> Result { if (!result.emitted) return result; return Result(result.code + slot) }').replace(
            'return Result(arguments.code + target)', 'return Result(0)')
        self.check(model.replace('BODY', 'var Int parentArguments = 0\n' + branch), '0 42 true\n', main_source=MAIN)
        self.check(model.replace('BODY', 'let slot = functionUnit.parentConstructorCall.parameterSlots()'), None,
                   "No overload of 'parameterSlots'", main_source=MAIN)

    def test_metadata(self):
        source = harness.WRITER.with_name('Es6UnitOrchestrator.flat').read_text()
        branch = source.split('metadataKind == "implements" })', 1)[1].split('result += owner', 1)[0]
        model = '''package probe
class Identity { public construct(visible Int value) {} }
class Entry { public construct(visible Identity? declarationIdentity = null) {} }
class Renderer {
    public metadataLiteral(Int value) -> Int { return value }
    public collect(Entry[] implemented) -> Int[] {
BODY
        return identityValues
    }
}
'''
        main = '''package probe
class Main {
    public static main() {
        let ids = Renderer().collect([Entry(Identity(7)), Entry(), Entry(Identity(3))])
        external { console.log(#{ids}.join(',')); }
    }
}
'''
        self.check(model.replace('BODY', branch.replace('String[]', 'Int[]')), '7,3\n', main_source=main)
        self.check(model.replace('BODY', 'let identityValues = [implemented[0].declarationIdentity.value]'),
                   None, "Unknown member 'value'", main_source=main)

    def test_factory_parent(self):
        source = harness.WRITER.with_name('Es6UnitEmitter.flat').read_text()
        parameter = source.split('public emitConstructorFactory(', 1)[1].split(',')[2].strip()
        model = MODEL.replace('BODY', 'return Result(parent(null) + parent("Base"))').replace(
            '        return Result(arguments.code + target)', '').replace('    public render',
            '    public parent(' + parameter + ') -> Int { return parentIdentity ? 42 : 0 }\n    public render')
        self.check(model, '42 42 false\n', main_source=MAIN)
        self.check(model.replace('String? parentIdentity', 'String parentIdentity'), None,
                   "Unknown function 'parent'", main_source=MAIN)

    def test_sections(self):
        source = harness.WRITER.with_name('Es6UnitOrchestrator.flat').read_text()
        branch = source.split('let emitted = emitTypeSections(typeUnit, ordinal)', 1)[1].split('let effects =', 1)[0]
        branch = branch.replace('Es6EmissionResult(diagnostic: emitted.diagnostic)', 'emitted.failure')
        model = MODEL.replace('class Renderer', '''class Emission {
    public construct(visible Result? sections, visible Result failure) {}
    visible Bool emitted => sections != null
}
class Renderer''').replace('BODY', '''let emitted = Emission(functionUnit.constructorDelegation == null ? null : Result(42), Result(0))
''' + branch).replace('Result(arguments.code + target)', 'Result(sections.code)')
        self.check(model, '0 42 false\n', main_source=MAIN)
        self.check(model.replace('Result(sections.code)', 'Result(emitted.sections.code)'), None,
                   "Unknown member 'code'", main_source=MAIN)

    def test_static_initializer_and_plan(self):
        source = harness.WRITER.with_name('Es6UnitOrchestrator.flat').read_text()
        init = source.split('for (field in loweredType.fieldUnits().filter({ _.staticField })) {')[1].split('if (!initializer.emitted)')[0]
        plan = source.split('var DeclarationIdentity? emptyFields = null')[1].split('if (loweredFunctions.any')[0]
        model = '''package probe
class Plan { visible Int fieldInitializer = 40 }
class Method { public construct(visible Plan? constructorPlan = null) {} }
class Field { public construct(visible Plan? initializer = null) {} }
class Renderer {
    public emit(Plan input) -> Int { return 2 }
    public render(Method? constructor, Field[] values) -> Int {
        var Int code
PLAN
            code += field
        }
        for (field in values) {
INIT
            code += initializer
        }
        return code
    }
}
'''
        main = '''package probe
class Main {
    public static main() {
        let result = Renderer().render(Method(Plan()), [Field(), Field(Plan())])
        let missing = Renderer().render(Method(), [Field()])
        external { console.log(#{result}, #{missing}); }
    }
}
'''
        model = model.replace('PLAN', plan.replace('BoundConstructorPlan', 'Plan')).replace('INIT', init.replace('statements.expressions.', ''))
        self.check(model, '42 0\n', main_source=main)
