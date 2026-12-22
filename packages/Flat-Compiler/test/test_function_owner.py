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
    def test_static(self):
        writer = WRITER.with_name('Es6ExpressionOrchestrator.flat').read_text()
        branch = writer.split('if (value.target.callableKind.value == "static-method") {', 1)[1].split('return Es6CodeResult(code: owner', 1)[0]
        branch = branch.replace('return missingCallOwner()', 'return "missing"')
        for invalid in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                model.write_text(MODEL)
                main.write_text(MAIN.replace('BODY', 'let owner = value.target.ownerType.declarationIdentity.value' if invalid else branch))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = first.with_suffix('.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1000:]
                        if invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("binding.unresolved-member: Unknown member 'declarationIdentity'", log)
                            self.assertIn('Main.flat:4:', log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'Box missing\n')
