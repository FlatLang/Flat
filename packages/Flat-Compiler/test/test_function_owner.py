"""Static function values require a checked declaring owner."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, WRITER

MODEL = '''package probe
class Identity { visible String value => "Box" }
class Owner { visible Identity declarationIdentity => Identity() }
class Target { public construct(visible Owner? ownerType = null) {} }
class Value { public construct(visible Target target) {} }
class Es6NameMangler { public static mangle(String name) -> String { return name } }
'''
MAIN = '''package probe
class Main {
    public static render(Value value) -> String {
BODY
        return owner
    }
    public static main() {
        let ok = render(Value(Target(Owner())))
        let missing = render(Value(Target()))
        external { console.log(#{ok}, #{missing}); }
    }
}
'''


class FunctionOwner(unittest.TestCase):
    def test_fragment_parent(self):
        writer = WRITER.with_name('Es6FragmentAssembler.flat').read_text()
        branch = writer.split('previous++\n            }\n', 1)[1].split('return failure("es6.type-parent-missing"', 1)[0]
        model = '''package probe
class Identity { public construct(visible Int value) {} }
class Section { public construct(visible Int identity, visible Identity? parentIdentity = null) {} }
class Sections {
    public any(predicate(Section entry) -> Bool) -> Bool { return predicate(Section(7)) }
}
'''
        source = '''package probe
class Main {
    public static check(Section section, Sections ordered) -> Bool {
BODY
        return true
    }
    public static main() {
        let ordered = Sections()
        let root = check(Section(1), ordered)
        let child = check(Section(2, Identity(7)), ordered)
        let orphan = check(Section(3, Identity(8)), ordered)
        external { console.log(#{root}, #{child}, #{orphan}); }
    }
}
'''
        self.check(source, model, branch + 'return false\n            }',
                   'return ordered.any({ _.identity == section.parentIdentity.value })',
                   "type.call-no-match: No overload of 'any'", 'true true false\n')

    def test_slots(self):
        writer = WRITER.with_name('Es6ExpressionOrchestrator.flat').read_text()
        branch = writer.split('normal default path.\n')[1].split('                let slots = String[]')[0]
        branch = branch.replace('parameterSlots[prefix]', 'parameterSlots.at(prefix)').replace('positions[prefix]', 'positions.at(prefix)')
        model = '''package probe
class Slots<T> {
    public construct(visible T item) {}
    visible Int count => 1
    public at(Int index) -> T { return item }
}
class Target {}
'''
        source = '''package probe
class Main {
    public static render(Slots<Int>? parameterSlots, Target? target = null) -> Int {
BODY
        return -1
    }
    public static main() {
        let ok = render(Slots<Int>(0))
        let permuted = render(Slots<Int>(1))
        let plain = render(null)
        external { console.log(#{ok}, #{permuted}, #{plain}); }
    }
}
'''
        self.check(source, model, branch + 'return 0\n            }\n            return prefix\n        }',
                   'return parameterSlots.count', "binding.unresolved-member: Unknown member 'count'", '1 0 -1\n')

    def test_parent(self):
        writer = WRITER.with_name('Es6ExpressionOrchestrator.flat').read_text()
        branch = writer.split('public emitParentTokens(BoundTypeUnit owner) -> Es6CodeResult {')[1].split('var String getters')[0]
        branch = branch.replace('return Es6CodeResult(code: "")', 'return 0').replace('return missingParentInstance()', 'return -1')
        iterable = writer.split('public emitParentTokens(')[1].split('for (parameter in ')[1].split(') {')[0]
        branch += 'var Int count = 0\nfor (parameter in ' + iterable + ') { count += parameter }\n'
        model = '''package probe
class Instance { public typeArguments() -> Int { return 41 } public genericParameters() -> Int[] { return [1] } }
class OwnerUnit { public construct(visible Instance? parentGenericDeclaration, visible Instance? parentInstance) {} }
'''
        source = '''package probe
class Main {
    public static render(OwnerUnit owner) -> Int {
BODY
        return types + count
    }
    public static main() {
        let instance = Instance()
        let ok = render(OwnerUnit(instance, instance))
        let plain = render(OwnerUnit(null, null))
        let missing = render(OwnerUnit(instance, null))
        external { console.log(#{ok}, #{plain}, #{missing}); }
    }
}
'''
        self.check(source, model, branch, 'let types = owner.parentInstance.typeArguments()\nlet count = 1',
                   "type.call-no-match: No overload of 'typeArguments'", '42 0 -1\n')

    def test_static(self):
        writer = WRITER.with_name('Es6ExpressionOrchestrator.flat').read_text()
        branch = writer.split('if (value.target.callableKind.value == "static-method") {', 1)[1].split('return Es6CodeResult(code: owner', 1)[0]
        branch = branch.replace('return missingCallOwner()', 'return "missing"')
        self.check(MAIN, MODEL, branch, 'let owner = value.target.ownerType.declarationIdentity.value',
                   "binding.unresolved-member: Unknown member 'declarationIdentity'", 'Box missing\n')

    def check(self, source, fixture, branch, unchecked, diagnostic, expected):
        for invalid in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                model.write_text(fixture)
                main.write_text(source.replace('BODY', unchecked if invalid else branch))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = first.with_suffix('.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1000:]
                        if invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn(diagnostic, log)
                            self.assertIn('Main.flat:4:', log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)
