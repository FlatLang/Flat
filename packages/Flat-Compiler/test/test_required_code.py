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
    def test_rendering(self):
        writer = WRITER.with_name('Es6StatementEmitter.flat').read_text()
        branch = writer.split('structured evaluation insertion point", segment.range))')[1].split('if (selected.semanticType')[0]
        source = '''package flat
class Main {
    public static backing(String? rendering) -> Bool {
BODY
            return true
        }
        return false
    }
    public static main() {
        let yes = backing("es6-string-backing")
        let no = backing("identity")
        external { console.log(#{yes}, #{no}); }
    }
}
'''
        model = STRING.replace('    public plus', '''    public equals(String other) -> Bool {
        var Bool same = false
        external { #{same} = #{text} === #{other.text}; }
        return same
    }
    public plus''')
        with tempfile.TemporaryDirectory() as tmp:
            main, text, plus = [Path(tmp, n + '.flat') for n in ('Main', 'String', 'PlusOperator')]
            text.write_text(model)
            plus.write_text('package flat/operators\ntrait PlusOperator<In, Out> { public plus(In other) -> Out }')
            for invalid in (False, True):
                body = 'if (rendering == "es6-string-backing") {' if invalid else branch.replace('segment.rendering', 'rendering')
                main.write_text(source.replace('BODY', body))
                for files in ((main, text, plus), (plus, text, main)):
                    with self.subTest(first=files[0].name, invalid=invalid):
                        out = Path(tmp, files[0].stem + str(invalid) + '.js')
                        run = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'flat/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1000:]
                        if invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("type.binary: Operator '==' is invalid", log)
                            self.assertIn('Main.flat:4:', log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true false\n')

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
        control = WRITER.with_name('Es6StatementOrchestrator.flat').read_text()
        for label, prefix in [('latch', '"if (!(" + condition.'), ('label', '" === " + label.'),
                              ('selected', '" = " + selected.')]:
            accesses[label] = 'result.' + control.split(prefix, 1)[1].split()[0]
        unit = WRITER.with_name('Es6UnitOrchestrator.flat').read_text()
        for name in ('defaults', 'body', 'delegation', 'arguments', 'initializer'):
            access = unit.split(' + ' + name + '.', 1)[1].split()[0]
            accesses['unit-' + name] = 'result.' + access.removesuffix(')') if name == 'body' else 'result.' + access
        # Concatenation formats missing text, but a required method parameter must still reject it.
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
                source = MAIN.replace('METHOD', method).replace('ACCESS', operand)
                if emitter == 'unchecked':
                    source = source.replace('prefix + result.code', 'prefix.plus(result.code)')
                files[0].write_text(source)
                for order in (files, files[::-1]):
                    with self.subTest(first=order[0].name, emitter=emitter):
                        out = Path(tmp, emitter + order[0].stem + '.js')
                        result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (result.stdout + result.stderr)[-1000:]
                        if emitter == 'unchecked':
                            self.assertNotEqual(result.returncode, 0)
                            self.assertFalse(out.exists())
                            self.assertIn("type.call-no-match: No overload of 'plus'", log)
                        else:
                            self.assertEqual(result.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10), 'ab\n')
