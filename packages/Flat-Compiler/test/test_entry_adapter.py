"""Entrypoint array adapter presence and owner validation, in either order."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / 'Flat-Compiler/dist/es6/index.js'
WRITER = ROOT / 'Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6EntrypointEmitter.flat'
MODEL = '''package probe
class Exception {}
class Identity { public construct(visible Int value = 3) {} }
class Owner {
    public construct(visible Identity declarationIdentity = Identity()) {}
    public value() -> Int { return 3 }
}
class Signature {
    public construct(visible Owner? ownerType = null) {}
    public parameterTypes() -> Int { return 4 }
}
class Kind { public kind() -> Int { return 1 } }
'''
MAIN = '''package probe
class Main {
    public static check(Kind type, Signature? arrayConstructor = null) -> Int {
        if (type.kind() == 0) return 0
        else if (CONDITION) {
BODY
            return inputs + selectedOwner.value()
        }
        return -1
    }
    public static mangle(Int value) -> Int { return value }
    public static name(Signature selected) -> Int {
OWNER
        return wrapper
    }
    public static main() {
        let found = name(Signature(Owner())) + check(Kind(), Signature(Owner()))
        let missing = check(Kind())
        let invalid = check(Kind(), Signature())
        external { console.log(#{found}, #{missing}, #{invalid}); }
    }
}
'''


class EntryAdapter(unittest.TestCase):
    def test_checked_adapter(self):
        writer = WRITER.read_text()
        branch = writer.split('} else if (type.kind() == "generic-instance"', 1)[1]
        condition = 'type.kind() == 1' + branch.split(') {', 1)[0]
        prefix = branch.split('let instance = (GenericInstanceSemanticType)type', 1)[1].split('if (instance.typeArguments()', 1)[0]
        prefix = prefix.replace('return failure("es6.entrypoint-signature", "Entrypoint arguments require exactly String[]")', 'return -1')
        prefix = prefix.replace('return failure("es6.entrypoint-adapter", "Array constructor requires an owner")', 'return -2')
        owner = writer.split('let target = selected.identity.declaration', 1)[1].split('let factory =', 1)[0].replace('Es6NameMangler.', 'Main.').replace('throw Exception("Selected argument constructor requires an owner")', 'throw Exception()')
        owner = owner.replace('var String wrapper', 'var Int wrapper')
        with tempfile.TemporaryDirectory() as tmp:
            main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
            model.write_text(MODEL)
            for index, body in enumerate((prefix, 'let inputs = arrayConstructor.parameterTypes()\nlet selectedOwner = Owner()')):
                main.write_text(MAIN.replace('OWNER', owner).replace('CONDITION', condition if not index else 'type.kind() == 1').replace('BODY', body))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=index):
                        out = Path(tmp, str(index) + first.stem + '.js')
                        result = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (result.stdout + result.stderr)[-1000:]
                        if index:
                            self.assertNotEqual(result.returncode, 0)
                            self.assertFalse(out.exists())
                            self.assertIn("type.call-no-match: No overload of 'parameterTypes'", log)
                            self.assertIn('Main.flat:6:', log)
                        else:
                            self.assertEqual(result.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10), '10 -1 -2\n')
