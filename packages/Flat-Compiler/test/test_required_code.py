"""A successful result supplies non-null text; a diagnostic is not empty code."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, STRING, WRITER

MAIN = '''package flat
class Result {
    public construct(visible String? code = null) {}
METHOD
}
class Main {
    public static append(String prefix, Result result) -> String { return prefix + ACCESS; }
    public static main() {
        let joined = append("a", Result("b"))
        external { console.log(#{joined.text}); }
    }
}
'''


class RequiredCode(unittest.TestCase):
    def test_checked_text(self):
        result = WRITER.with_name('Es6CodeResult.flat').read_text()
        method = result.partition('    public requireCode(')[2]
        if method:
            method = '    public requireCode(' + method.split('\n    }')[0] + '\n    }'
        accesses = {}
        for emitter in ('Es6ConstructorPlanEmitter', 'Es6UnitOrchestrator', 'Es6ExpressionOrchestrator'):
            source = WRITER.with_name(emitter + '.flat').read_text()
            operand = source.split('name + " = " + ', 1)[1].split(' + ', 1)[0]
            accesses[emitter] = 'result.' + operand.split('.', 1)[1]
        expressions = WRITER.with_name('Es6ExpressionEmitter.flat').read_text()
        declaration = expressions.split('public emitDeclarationValue(', 1)[1].split('\n    }', 1)[0]
        accesses['declaration'] = 'result.' + declaration.split('"(" + local.', 1)[1].split(' + ', 1)[0]
        orchestration = WRITER.with_name('Es6ExpressionOrchestrator.flat').read_text()
        location = orchestration.split('" = " + location.', 1)[1].split(' + ', 1)[0]
        accesses['postfix'] = 'result.' + location
        for label, prefix in [('size', '"new Array(" + size.'), ('callee', '"(" + functionValue.'),
                              ('lazy', 'value.setup + "return " + value.'), ('token', '"() { return " + token.')]:
            accesses[label] = 'result.' + orchestration.split(prefix, 1)[1].split(' + ', 1)[0]
        statements = WRITER.with_name('Es6StatementEmitter.flat').read_text()
        for label, prefix in [('external', '"{\\n" + nested.'), ('switch', '"case " + label.'),
                              ('local', 'name + " = " + initializer.'), ('throw', '"throw " + value.')]:
            accesses[label] = 'result.' + statements.split(prefix, 1)[1].split(' + ', 1)[0]
        accesses['unchecked'] = 'result.code'
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, source in [('Main', ''), ('String', STRING), ('PlusOperator',
                    'package flat/operators\ntrait PlusOperator<In, Out> { public plus(In other) -> Out }'),
                    ('Exception', 'package flat\nclass Exception { public construct(String reason) {} }')]:
                path = Path(tmp, name + '.flat')
                path.write_text(source)
                files.append(path)
            for emitter, operand in accesses.items():
                files[0].write_text(MAIN.replace('METHOD', method).replace('ACCESS', operand))
                for order in (files, files[::-1]):
                    with self.subTest(first=order[0].name, emitter=emitter):
                        out = Path(tmp, emitter + order[0].stem + '.js')
                        result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (result.stdout + result.stderr)[-1000:]
                        if emitter == 'unchecked':
                            self.assertNotEqual(result.returncode, 0)
                            self.assertFalse(out.exists())
                            self.assertIn('String addition requires a declared text conversion contract', log)
                        else:
                            self.assertEqual(result.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10), 'ab\n')
