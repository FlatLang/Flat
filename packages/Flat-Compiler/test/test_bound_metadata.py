"""Compile the Bound IR metadata constructors with isolated evidence types."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGES = Path(__file__).resolve().parents[2]
CLI = PACKAGES / 'Flat-Compiler/dist/es6/index.js'
METADATA = PACKAGES / 'Flat-Bound-IR/src/flat/bound/BoundTypeMetadataExpression.flat'
TYPES = '''package flat/semantic/types
class SemanticType { public value() -> Int => 1 }
class SemanticTypes { public static objectType() -> SemanticType => SemanticType() }
class Identity { public construct(visible Int value) {} }
class UserClassSemanticType { public construct(visible Identity declarationIdentity) {} }
class GenericParameterSemanticType { public construct(visible Identity ownerIdentity, visible Bool runtimeReified) {} }
'''
MAIN = '''package flat/bound
import flat/compiler/models
import flat/semantic/types
class Exception { public construct(String message) {} }
class BoundExpression {
    public construct(visible SourceRange range, visible SemanticType semanticType) {}
    public expressionKind() -> String => "base"
}
class Kind { visible String value = "constructor" }
class Target { visible Kind callableKind = Kind() }
class BoundCallExpression { visible Target target = Target(); visible SemanticType semanticType = SemanticType() }
class Main {
    public static main() {
        let range = SourceRange()
        let owner = UserClassSemanticType(Identity(1))
        let meta = SemanticType()
        let parameter = GenericParameterSemanticType(Identity(1), true)
        let init = BoundCallExpression()
        let runtime = BoundTypeMetadataExpression(range, owner, meta, false, null, parameter)
        let plain = BoundTypeMetadataExpression(range, owner)
        let declared = BoundTypeMetadataExpression(range, owner, meta, false, init)
        let token = runtime.runtimeParameter
        let absent = plain.initializer
        let tree = declared.initializer
        var Int rejected = 0
        try { BoundTypeMetadataExpression(range, owner, meta, false, init, parameter) }
        catch (Exception error) { rejected++ }
        try { BoundTypeMetadataExpression(range, owner, meta, true, null, parameter) }
        catch (Exception error) { rejected++ }
        try { BoundTypeMetadataExpression(range, owner, meta, true, init) }
        catch (Exception error) { rejected++ }
        external js { console.log(#{token} === #{parameter}, #{absent} === null, #{tree} === #{init}, #{rejected}); }
    }
}
'''


class BoundMetadata(unittest.TestCase):
    def test_metadata_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            main, types, models = [Path(tmp, name + '.flat') for name in ('Main', 'Types', 'SourceRange')]
            types.write_text(TYPES)
            models.write_text('package flat/compiler/models\nclass SourceRange {}\n')
            files = [main, types, models, METADATA]
            for case, args in enumerate(('range, owner, meta, false, null, parameter',
                                         'null, owner, meta, false, null, parameter',
                                         'range, owner, meta, false, parameter, null',
                                         'range, owner, meta, false, null, init')):
                main.write_text(MAIN.replace('range, owner, meta, false, null, parameter', args))
                for i, order in enumerate((files, files[::-1])):
                    with self.subTest(case=case, order=i):
                        out = Path(tmp, f'{case}-{i}.js')
                        result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'flat/bound/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = result.stdout + result.stderr
                        if not case:
                            self.assertEqual(result.returncode, 0, log[-800:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true true true 3\n')
                        else:
                            self.assertNotEqual(result.returncode, 0)
                            self.assertFalse(out.exists())
                            record, = next(json.loads(line)['records'] for line in log.splitlines()
                                           if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                            self.assertEqual(record['code'], 'type.call-no-match')
                            self.assertTrue(main.samefile(record['source']))
                            span = record['range']
                            self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                             (19, 23, 19, 23 + len(f'BoundTypeMetadataExpression({args})')))
