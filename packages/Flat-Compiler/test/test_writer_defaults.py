"""Only present parameter defaults reach the required expression emitter."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / 'Flat-Compiler/dist/es6/index.js'
WRITER = ROOT / 'Flat-ES6-Bound-Writer/src/flat/writer/es6/bound'
MODEL = '''package probe
class Expr { public construct(visible Int n) {} }
class Parameter { public construct(visible Expr? defaultValue = null, visible Bool lazyParameter = false) {} }
class Expressions {
    public emit(Expr operand) -> Int { return operand.n }
    public emitDeferred(Expr operand) -> Int { return operand.n + 10 }
}
'''
MAIN = '''package probe
class Main {
    public static check(Parameter parameter, Expressions expressions) -> Int {
BODY
        return 0
    }
    public static main() {
        let emitter = Expressions()
        let absent = check(Parameter(), emitter)
        let present = check(Parameter(Expr(3)), emitter)
        let lazy = check(Parameter(Expr(7), true), emitter)
        external { console.log(#{absent}, #{present}, #{lazy}); }
    }
}
'''


class WriterDefaults(unittest.TestCase):
    def test_selected_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
            model.write_text(MODEL)
            for name in ('Es6ConstructorPlanEmitter', 'Es6UnitOrchestrator', 'Es6ExpressionOrchestrator', 'invalid'):
                if name == 'invalid':
                    body = 'return expressions.emit(parameter.defaultValue)'
                else:
                    source = (WRITER / (name + '.flat')).read_text()
                    start = source.index('for (parameter in ', source.index('var String defaults') if name != 'Es6UnitOrchestrator' else source.index('parameterDefaults('))
                    loop = source[start:source.index('if (!', source.index('.emit(', start))]
                    body = loop.split('{', 1)[1].replace('continue', 'return 0')
                    if name == 'Es6ExpressionOrchestrator':
                        body = body.split('parameters.add(name)')[1].replace('nested.emit', 'expressions.emit')
                    body = body.replace('statements.expressions', 'expressions')
                    body += 'return ' + ('selected' if name == 'Es6ExpressionOrchestrator' else 'value')
                    if '{' in body:
                        body += '\n        }'
                main.write_text(MAIN.replace('BODY', body))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(name=name, first=first.name):
                        out = Path(tmp, name + first.stem + '.js')
                        result = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (result.stdout + result.stderr)[-1100:]
                        if name == 'invalid':
                            self.assertNotEqual(result.returncode, 0)
                            self.assertFalse(out.exists())
                            self.assertIn("No overload of 'emit'", log)
                            self.assertIn('Main.flat:4:', log)
                        else:
                            self.assertEqual(result.returncode, 0, log)
                            expected = '0 3 17\n' if name == 'Es6UnitOrchestrator' else '0 3 7\n'
                            self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10), expected)
