"""Check the writer's optional scope boundary without weakening required calls."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, WRITER

MODEL = '''package probe
class Es6NativeScope {}
class Plan {
    public referenceName(String identity, SCOPE scope) -> String {
        if (scope) return "hidden"
        return identity
    }
}
class Symbol { visible String value => "local" }
class Expression { public construct(visible Symbol? staticOwner = null) {} visible Symbol symbolIdentity => Symbol() }
class Es6NameMangler { public static mangle(String identity) -> String { return identity } }
'''
MAIN = '''package probe
class Main {
    public static render(Expression expression, Plan? namePlan, Es6NativeScope? scope) -> String {
BODY
        return CODE
    }
    public static main() {
        let plain = render(Expression(), Plan(), null)
        let hidden = render(Expression(), Plan(), Es6NativeScope())
        let fallback = render(Expression(Symbol()), null, null)
        external { console.log(#{plain}, #{hidden}, #{fallback}); }
    }
}
'''


class NativeReference(unittest.TestCase):
    def test_scope(self):
        plan = WRITER.with_name('Es6NativeNamePlan.flat').read_text()
        scope = plan.split('public referenceName(String identity, ')[1].split(' scope)')[0]
        expression = WRITER.with_name('Es6ExpressionEmitter.flat').read_text()
        body = expression.split('reference emission requires an expression")\n')[1].split('        return Es6CodeResult')[0]
        code = expression.split('reference emission requires an expression")\n')[1].split('return Es6CodeResult(code: ')[1].split(')\n    }')[0]
        for invalid in ('', 'scope', 'owner'):
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                model.write_text(MODEL.replace('SCOPE', 'Es6NativeScope' if invalid == 'scope' else scope))
                main.write_text(MAIN.replace('BODY', body).replace('CODE', 'expression.staticOwner.value' if invalid == 'owner' else code))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = first.with_suffix('.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1000:]
                        if invalid == 'owner':
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("binding.unresolved-member: Unknown member 'value'", log)
                            self.assertIn('Main.flat:', log)
                            self.assertFalse(out.exists())
                        elif invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("type.call-no-match: No overload of 'referenceName'", log)
                            self.assertIn('Main.flat:4:', log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'local hidden local.local\n')
