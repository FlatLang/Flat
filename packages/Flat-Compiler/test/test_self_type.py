"""Replay the binder's self type without making mutable parameter arrays covariant."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
CLI = PACKAGE / 'dist/es6/index.js'
BINDING = PACKAGE.parent / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
MODEL = '''package probe
class SemanticType {}
class UserClassSemanticType extends SemanticType {}
class GenericParameterSemanticType extends SemanticType {}
class GenericInstanceSemanticType extends SemanticType {
    public construct(visible UserClassSemanticType owner, visible SemanticType[] arguments) {}
}
'''
MAIN = '''package probe
class Main {
    public construct(visible GenericParameterSemanticType[] classParameters) {}
    SELF
    public static main() {
        let type = UserClassSemanticType()
        let first = GenericParameterSemanticType()
        let second = GenericParameterSemanticType()
        let raw = Main(GenericParameterSemanticType[]).selfType(type)
        let result = Main([first, second]).selfType(type)
        let applied = (GenericInstanceSemanticType)result
        let args = applied.arguments
        external js { console.log(#{raw} === #{type}, #{args}[0] === #{first}, #{args}[1] === #{second}); }
    }
}
'''


class SelfType(unittest.TestCase):
    def test_owner_arguments(self):
        binder = (BINDING / 'PrimitiveClassBinder.flat').read_text()
        start = binder.index('selfType(UserClassSemanticType type)')
        method = binder[start:binder.index('\n    }', start) + 6]
        parameters = (BINDING / 'PrimitiveClassParameters.flat').read_text()
        start = parameters.index('public static selfType(')
        helper = parameters[start:parameters.index('\n    }', start) + 6]
        with tempfile.TemporaryDirectory() as tmp:
            main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
            model.write_text(MODEL + 'class PrimitiveClassParameters { ' + helper + ' }\n')
            for invalid in (False, True):
                body = 'selfType(UserClassSemanticType type) -> SemanticType { return GenericInstanceSemanticType(type, classParameters) }' if invalid else method
                main.write_text(MAIN.replace('SELF', body))
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = Path(tmp, f'{first.stem}-{invalid}.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main',
                                              'probe/Main', '-o', out], cwd=tmp, text=True,
                                             capture_output=True, timeout=60)
                        log = run.stdout + run.stderr
                        if not invalid:
                            self.assertEqual(run.returncode, 0, log[-1200:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                             'true true true\n')
                            continue
                        self.assertEqual(run.returncode, 1, log[-1200:])
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'])
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.call-no-match', record)
                        self.assertIn("'GenericInstanceSemanticType'", record['message'])
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        self.assertEqual(report['diagnosticCount'], 1)
                        self.assertEqual(record['range'], dict(startLine=4, startColumn=67, endLine=4,
                                                               endColumn=117, startTokenIndex=25, endTokenIndex=31))
