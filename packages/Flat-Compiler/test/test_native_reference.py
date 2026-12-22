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
class Expression { visible Symbol symbolIdentity => Symbol() }
class Es6NameMangler { public static mangle(String identity) -> String { return "fallback" } }
'''
MAIN = '''package probe
class Main {
    public static render(Expression expression, Plan? namePlan, Es6NativeScope? scope) -> String {
BODY
        return field
    }
    public static main() {
        let plain = render(Expression(), Plan(), null)
        let hidden = render(Expression(), Plan(), Es6NativeScope())
        let fallback = render(Expression(), null, null)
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
        for invalid in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                model.write_text(MODEL.replace('SCOPE', 'Es6NativeScope' if invalid else scope))
                main.write_text(MAIN.replace('BODY', body))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = first.with_suffix('.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1000:]
                        if invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("type.call-no-match: No overload of 'referenceName'", log)
                            self.assertIn('Main.flat:4:', log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'local hidden fallback\n')
