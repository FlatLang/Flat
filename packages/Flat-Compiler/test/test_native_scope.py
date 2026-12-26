"""Root scopes terminate traversal; child scopes retain their actual parent."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, WRITER

PLAN = WRITER.with_name('Es6NativeNamePlan.flat')
MAIN = '''package probe
class Main {
    public static main() {
        let root = Es6NativeScope()
        let child = Es6NativeScope(root)
        let absent = root.parent == null
        let linked = child.parent == root
        external { console.log(#{absent}, #{linked}); }
    }
}
'''


class NativeScope(unittest.TestCase):
    def check(self, source, expected, error=None, main_source=MAIN):
        with tempfile.TemporaryDirectory() as tmp:
            main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Scope.flat')
            main.write_text(main_source)
            model.write_text(source)
            for first, second in ((main, model), (model, main)):
                with self.subTest(first=first.name, error=error):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                    if error:
                        self.assertNotEqual(run.returncode, 0)
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in run.stdout.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['cleanupSettled'], report)
                        if report['complete']:
                            diagnostics = [f"{record['code']}: {record['message']}"
                                           for record in report['records']
                                           if Path(record['source']).resolve() == model.resolve()]
                            self.assertTrue(any(error in line for line in diagnostics), diagnostics)
                        else:
                            # Some binding failures are reported only as a terminal failure.
                            self.assertIn(error, report['terminalFailure'])
                            self.assertIn(model.name, report['terminalFailure'])
                    else:
                        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)

    def test_optional_comment(self):
        writer = PLAN.with_name('Es6StatementEmitter.flat').read_text()
        branch = writer.split('for (segment in statement.segmentValues()) {')[1].split('} else if (!segment.interpolated())')[0]
        branch = branch.replace('code += "/* " + ', 'return ').split(' + " */"')[0]
        fixture = '''package probe
class Payload { public replace(String search, String replacement) -> Bool { return true } }
class Segment { public construct(visible Payload? commentText = null) {} }
class Renderer {
    public static checked(Segment segment) -> Bool {
BODY
        }
        return false
    }
}
'''
        self.check(fixture.replace('BODY', branch), 'true false\n', main_source='''package probe
class Main {
    public static main() {
        let present = Renderer.checked(Segment(Payload()))
        let absent = Renderer.checked(Segment())
        external { console.log(#{present}, #{absent}); }
    }
}
''')
        self.check(fixture.replace('BODY', 'if (segment.commentText) { return segment.commentText.replace("a", "b")'), None,
                   "type.call-no-match: No overload of 'replace'", main_source='package probe\nclass Main { public static main() {} }')

    def test_external_operand(self):
        writer = PLAN.with_name('Es6StatementEmitter.flat').read_text()
        branch = writer.split('nested.requireCode() + "}"')[1].split('if (!emitted.emitted)')[0].split('} else', 1)[1]
        receiver = writer.split('if (mode == "es6-string-backing") {')[1].split('.semanticType.value()')[0].split('if (')[1]
        branch += 'if (emitted) { if (' + receiver + '.semanticType.value()) return true }\n'
        fixture = '''package probe
class TypeInfo { public value() -> Bool { return true } }
class Operand { visible TypeInfo semanticType => TypeInfo() }
class Segment { public construct(visible Operand? value = null) {} }
class Expressions { public emit(Operand selected) -> Bool { return true } }
class Exception { public construct(String reason) {} }
class Renderer {
    public static checked(Segment segment, Expressions expressions) -> Bool {
        if (!segment) return false
        else BODY
            return false
        }
        return false
    }
}
'''
        main = '''package probe
class Main {
    public static main() {
        let present = Renderer.checked(Segment(Operand()), Expressions())
        external { console.log(#{present}); }
    }
}
'''
        self.check(fixture.replace('BODY', branch), 'true\n', main_source=main)
        self.check(fixture.replace('BODY', '{ let emitted = expressions.emit(segment.value)'), None,
                   "type.call-no-match: No overload of 'emit'", main_source=main)

    def test_conversion(self):
        writer = PLAN.with_name('Es6StatementOrchestrator.flat').read_text()
        branch = writer.split('let value = (BoundLocalDeclarationStatement)statement')[1].split('return statements.emitInitializedLocal')[0]
        branch = branch.replace('return statements.emitUninitializedLocal(value, expressions)', 'return 0').replace('return missingConversion()', 'return -1')
        args = writer.split('return statements.emitInitializedLocal')[1].split('value.local.semanticType, ')[1].split('))')[0]
        fixture = '''package probe
class Operand {}
class Proof {}
class Local { public construct(visible Operand? initializer = null, visible Proof? conversion = null) {} }
class Renderer {
    public static convert(Operand operand, Proof proof) -> Int { return 42 }
    public static checked(Local value) -> Int {
BODY
    }
}
'''
        main = '''package probe
class Main {
    public static main() {
        let present = Renderer.checked(Local(Operand(), Proof()))
        let absent = Renderer.checked(Local())
        let invalid = Renderer.checked(Local(Operand()))
        external { console.log(#{present}, #{absent}, #{invalid}); }
    }
}
'''
        self.check(fixture.replace('BODY', branch + 'return convert(' + args + ')'), '42 0 -1\n', main_source=main)
        for bad in ('value.initializer, Proof()', 'Operand(), value.conversion'):
            self.check(fixture.replace('BODY', 'return convert(' + bad + ')'), None,
                       "No overload of 'convert'", main_source=main)

    def test_scope_walk(self):
        writer = PLAN.with_name('Es6StatementOrchestrator.flat').read_text()
        walk = writer.split('scopeClosures(BoundStatement[] values) -> String {')[1].split('        return code\n')[0]
        walk = walk.replace('var String code = ""', 'var Int code = 0').replace('code += "}\\n"', 'code += 1')
        walk = walk.replace('            if (!value.class.isOfType(BoundLocalDeclarationStatement.class)) continue\n', '').replace('(BoundLocalDeclarationStatement)value', 'value')
        fixture = '''package probe
class Identity { visible Int value => 7 }
class Reference { visible Identity symbolIdentity => Identity() }
class Local { visible Reference local => Reference() }
class Plan { public opensScope(Int id) -> Bool { return id == 7 } }
class Expressions { public construct(visible Plan? namePlan = null) {} }
class Renderer {
    public static count(Expressions expressions, Local[] values) -> Int {
BODY
        return code
    }
}
'''
        main = '''package probe
class Main {
    public static main() {
        let found = Renderer.count(Expressions(Plan()), [Local()])
        let absent = Renderer.count(Expressions(), [Local()])
        external { console.log(#{found}, #{absent}); }
    }
}
'''
        self.check(fixture.replace('BODY', walk), '1 0\n', main_source=main)
        self.check(fixture.replace('BODY', 'var Int code = 0\nif (expressions.namePlan.opensScope(7)) code += 1'), None,
                   "No overload of 'opensScope'", main_source=main)

    def test_class_parent(self):
        writer = PLAN.with_name('Es6UnitEmitter.flat').read_text()
        method = writer.split('    public emitClass(', 1)[1].split('    public emitClass(String stableIdentity, String[] methods)')[0]
        method = method.replace('return "class " + name + extension + " {\\n" + indent(fields.join("") + methods.join(""), "  ") + "}\\n"', 'return name + extension')
        fixture = '''package probe
class Es6NameMangler { public static mangle(String name) -> String { return name } }
class Renderer {
    public emitClass(''' + method + '}\n'
        main = '''package probe
class Main {
    public static main() {
        let renderer = Renderer()
        let root = renderer.emitClass("Base", String[], String[])
        let child = renderer.emitClass("Child", "Base", String[], String[])
        external { console.log(#{root}, #{child}); }
    }
}
'''
        self.check(fixture, 'Base Child extends Base\n', main_source=main)
        self.check(fixture.replace('String? parentIdentity', 'String parentIdentity'), None,
                   "Unknown function 'emitClass'", main_source=main)

    def test_parent(self):
        scope = PLAN.read_text().split('class Es6NativeScope {')[1]
        field = next(line for line in scope.splitlines() if line.endswith(' parent'))
        source = '''package probe
class Es6NativeScope {
FIELD
    public construct(Es6NativeScope? parent = null) { this.parent = parent }
}
'''.replace('FIELD', field)
        self.check(source, 'true true\n')
        self.check(source.replace('Es6NativeScope? parent\n', 'Es6NativeScope parent\n'), None,
                   'Member assignment type mismatch')
