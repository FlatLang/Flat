"""A successful result supplies non-null text; a diagnostic is not empty code."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_guard_write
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
        let missing = backing(null)
        external { console.log(#{yes}, #{no}, #{missing}); }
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
            # Source literals lift to canonical String; a native reference does not.
            native = '''package flat
class Main {
    public static backing(String? rendering, native String raw) -> Bool {
        if (rendering == raw) return true
        return false
    }
    public static main() {}
}
'''
            for case, program in [('writer', source.replace('BODY', branch.replace('segment.rendering', 'rendering'))),
                                  ('literal', source.replace('BODY', 'if (rendering == "es6-string-backing") {')),
                                  ('native', native)]:
                main.write_text(program)
                for files in ((main, text, plus), (plus, text, main)):
                    with self.subTest(first=files[0].name, case=case):
                        out = Path(tmp, files[0].stem + case + '.js')
                        before = set(Path(tmp).iterdir())
                        run = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                             cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = run.stdout + run.stderr
                        if case != 'native':
                            self.assertEqual(run.returncode, 0, log[-1000:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                             'true false false\n')
                            continue
                        self.assertNotEqual(run.returncode, 0)
                        self.assertFalse(out.exists())
                        self.assertEqual(set(Path(tmp).iterdir()), before)
                        report, = [json.loads(row) for row in log.splitlines()
                                   if row.startswith('{"schema":"flat.compiler.diagnostics.v1"')]
                        self.assertTrue(report['complete'] and report['cleanupSettled'], report)
                        self.assertEqual(report['diagnosticCount'], 1)
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.binary')
                        self.assertIn("Operator '==' is invalid", record['message'])
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        self.assertEqual(record['range'], dict(startLine=4, startColumn=13, endLine=4,
                                                               endColumn=29, startTokenIndex=22, endTokenIndex=25))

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


class ProductionPhase(unittest.TestCase):
    def _phase_fixture(self):
        driver = (CLI.parents[2] / 'src/flat/compiler/CompilerProductionDriver.flat').read_text()
        start = driver.index('    public static reverseOrder(')
        end = driver.index('\n    }', driver.index('    static requireMode(', start))
        methods = driver[start:end + len('\n    }')]
        support = '''package flat
class String {
    visible native String text
    public construct(native String value) { this.text = value }
    public equals(String other) -> Bool {
        var Bool result = false
        external js { #{result} = #{text} === #{other.text}; }
        return result
    }
    public startsWith(String prefix) -> Bool {
        var Bool result = false
        external js { #{result} = #{text}.startsWith(#{prefix.text}); }
        return result
    }
    public endsWith(String suffix) -> Bool {
        var Bool result = false
        external js { #{result} = #{text}.endsWith(#{suffix.text}); }
        return result
    }
}
'''
        extra = [('CompilerProductionDriver.flat', 'package flat/compiler\nclass CompilerProductionDriver {\n' + methods + '\n}\n'),
                 ('Exception.flat', '''package flat
class Exception {
    public construct(String message) { external js { console.error(#{message.text}); } }
}
''')]
        main = '''package probe
import flat/compiler/CompilerProductionDriver
class Main {
    public static show(String mode) {
        let phase = CompilerProductionDriver.cancellationPhase(mode)
        let reverse = CompilerProductionDriver.reverseOrder(mode)
        let label = phase ?: "none"
        external js { console.log(#{label.text}, #{reverse}); }
    }
    public static main() {
        show("forward")
        show("reverse")
        show("cancel-after-read")
        show("cancel-after-read-forward")
        show("cancel-after-read-reverse")
        show("cancel-after-stage")
        show("cancel-after-stage-forward")
        show("cancel-after-stage-reverse")
    }
}
'''
        return main, support, extra

    def test_cancellation_phase(self):
        main, support, extra = self._phase_fixture()
        test_guard_write.GuardWrite.check(self, main, support=support, extra=extra,
                                          expected='none false\nnone true\nread false\nread false\nread true\nstage false\nstage false\nstage true\n')

    def test_cancellation_phase_invalid(self):
        main, support, extra = self._phase_fixture()
        invalid = main.replace('show("forward")', 'show("cancel-after-read-unknown")')
        test_guard_write.GuardWrite.check(self, invalid, support=support, extra=extra,
                                          thrown='Unknown production observation scenario')

    def test_cancellation_phase_required_return(self):
        _, support, extra = self._phase_fixture()
        misuse = '''package probe
import flat/compiler/CompilerProductionDriver
class Main {
    public static required(String mode) -> String {
        return CompilerProductionDriver.cancellationPhase(mode)
    }
    public static main() {}
}
'''
        test_guard_write.GuardWrite.check(self, misuse, ('type.return', "Method 'required' cannot return", (5, 16, 5, 64)),
                                          support=support, extra=extra)
