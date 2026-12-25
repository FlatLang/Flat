"""Replay the applied-property owner predicate with optional signature owners."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
CLI = PACKAGE / 'dist/es6/index.js'
PROPERTY = PACKAGE.parent / 'Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveAppliedProperty.flat'
MODEL = '''package probe
class Type { public construct(visible Int id) {} public value() -> Int { return id } }
class Owner { public construct(visible Type declarationType) {} }
class Origin { visible Int ordinal => 0 visible Int startTokenIndex => 0 visible Kind snapshot => Kind() }
class Declaration { visible Origin syntaxIdentity => Origin() }
class Method { visible Origin range => Origin() visible Bool publicMethod => true visible Bool propertyGetter => true }
class PrimitiveClassSyntax { public methodValues() -> Method[] => [Method()] }
class Kind { visible Declaration declaration => Declaration() visible String value => "instance-method" }
class Access { visible String memberName => "ready" }
class Inputs { visible Bool isEmpty => true }
class GenericDeclaration {}
class Exception { public construct(visible String message) {} }
class PrimitiveClassBinder {
    public static memberFailure(Access access, String code, String message) -> Exception => Exception(message)
}
class CallableSignature {
    visible Kind identity => Kind()
    visible GenericDeclaration? ownerGenericDeclaration = null
    public construct(visible Type? ownerType) {}
    visible Kind callableKind => Kind()
    visible String name => "ready"
    public parameterTypes() => Inputs()
}
'''
MAIN = '''package probe
class Main {
    public static matches(CallableSignature[] constructors, Owner owner, Access access) -> Bool {
        let field = false
        let externalRead = true
        var Bool inaccessible = false
        var Bool ordinary = false
        let syntax = PrimitiveClassSyntax()
        PREDICATE
        return getter != null
    }
    public static main() {
        let owner = Owner(Type(7))
        let hit = matches([CallableSignature(null), CallableSignature(Type(7))], owner, Access())
        let miss = matches([CallableSignature(Type(8))], owner, Access())
        let absent = matches([CallableSignature(null)], owner, Access())
        external js { console.log(#{hit}, #{miss}, #{absent}); }
    }
}
'''


class AppliedProperty(unittest.TestCase):
    def test_optional_syntax(self):
        import test_guard_write

        text = PROPERTY.read_text()
        setup = text.split('let identity = owner.declarationType.declarationIdentity', 1)[1].split('let externalRead', 1)[0]
        predicate = text[text.index('var CallableSignature? property'):text.index('if (selected &&')].strip()
        model = MODEL.replace('class Access {', 'class Access { visible Bool safeAccess => true') + '''
class Context {
    public classFor(Int identity) -> PrimitiveClassSyntax? {
        external js { console.log("lookup"); }
        return PrimitiveClassSyntax()
    }
}
'''
        main = MAIN.replace('Access access)', 'Access access, Context? context = null)')
        main = main.replace('let syntax = PrimitiveClassSyntax()', 'let identity = 7' + setup).replace('PREDICATE', predicate)
        main = main.replace('let hit =', '''let checked = matches([CallableSignature(Type(7))], owner, Access(), Context())
        let hit =''').replace('console.log(#{hit}', 'console.log(#{checked}, #{hit}')
        test_guard_write.GuardWrite.check(self, main, support=model, expected='lookup\ntrue true false false\n')

    def test_owner(self):
        text = PROPERTY.read_text()
        predicate = text[text.index('var CallableSignature? property'):text.index('if (selected &&')].strip()
        for invalid in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                main.write_text(MAIN.replace('PREDICATE', predicate.replace('!declaringType || ', '') if invalid else predicate))
                model.write_text(MODEL)
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = first.with_suffix('.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main',
                                              'probe/Main', '-o', out], cwd=tmp, text=True,
                                             capture_output=True, timeout=60)
                        log = run.stdout + run.stderr
                        if not invalid:
                            self.assertEqual(run.returncode, 0, log[-1200:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                             'true false false\n')
                            continue
                        self.assertEqual(run.returncode, 1, log[-1200:])
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'])
                        record, = report['records']
                        self.assertEqual(report['diagnosticCount'], 1)
                        self.assertEqual(record['code'], 'semantic.primitive-expression')
                        self.assertEqual(record['message'], "No overload of 'value' accepts the supplied receiver and arguments")
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        self.assertEqual(record['range'], dict(startLine=13, startColumn=25,
                                                               endLine=13, endColumn=46,
                                                               startTokenIndex=74, endTokenIndex=79))
