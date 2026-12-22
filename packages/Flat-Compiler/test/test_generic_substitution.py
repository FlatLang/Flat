"""Compile the production lookup against small parameter and type doubles."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / 'Flat-Compiler/dist/es6/index.js'
SOURCE = ROOT / 'Flat-Type-System/src/flat/semantic/types/GenericSubstitution.flat'
HEADER = '''package probe
class GenericSubstitution {
    public construct(visible GenericParameterSemanticType[] parameters, visible SemanticType[] arguments) {}
'''
MAIN = '''package probe
class SemanticType { public construct(visible Int id) {} }
class GenericParameterSemanticType { public construct(visible Int id) {} public value() -> Int => id }
class Main {
    public static main() {
        let keys = GenericParameterSemanticType[]
        keys.add(GenericParameterSemanticType(1))
        keys.add(GenericParameterSemanticType(2))
        let values = SemanticType[]
        values.add(SemanticType(7))
        values.add(SemanticType(9))
        let map = GenericSubstitution(keys, values)
        let hit = map.argumentFor(GenericParameterSemanticType(2))
        let miss = map.argumentFor(GenericParameterSemanticType(3))
        let result = hit ?: SemanticType(0)
        external js { console.log(#{result.id}, #{miss} === null); }
    }
}
'''


class GenericSubstitutionTests(unittest.TestCase):
    def test_lookup(self):
        source = SOURCE.read_text()
        lookup = source[source.index('    public argumentFor('):source.index('    public apply(')]
        for case in ('actual', 'required', 'unguarded'):
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, SOURCE.name)
                method = lookup
                if case == 'required':
                    # Restore the original required result and explicit null return.
                    method = lookup.replace('-> SemanticType? => null', '-> SemanticType')
                    method = method.rstrip()[:-1] + '    return null\n    }\n'
                model.write_text(HEADER + method + '}\n')
                main.write_text(MAIN.replace('hit ?: SemanticType(0)', 'miss.id').replace('#{result.id}', '#{result}')
                                if case == 'unguarded' else MAIN)
                for first, second in ((main, model), (model, main)):
                    with self.subTest(case=case, first=first.name):
                        out = first.with_suffix('.js')
                        result = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main',
                                                 '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = result.stdout + result.stderr
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'], report)
                        if case == 'actual':
                            self.assertEqual(result.returncode, 0, log[-900:])
                            self.assertEqual(report['records'], [])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '9 true\n')
                            continue
                        self.assertEqual(result.returncode, 1)
                        self.assertFalse(out.exists())
                        self.assertEqual(report['diagnosticCount'], 1)
                        record, = report['records']
                        if case == 'required':
                            self.assertEqual(record['code'], 'type.return')
                            self.assertIn("Method 'argumentFor' cannot return 'null' as 'class:", record['message'])
                            expected = model, 10, 16, 20
                        else:
                            self.assertEqual(record['code'], 'binding.unresolved-member')
                            self.assertIn("Unknown member 'id' on 'nullable:class:", record['message'])
                            expected = main, 15, 22, 29
                        path, line, start, end = expected
                        self.assertEqual(record['source'], str(path.resolve()))
                        span = record['range']
                        self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                         (line, start, line, end))
