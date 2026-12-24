"""Run writer result constructors with local diagnostic and payload stand-ins."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
WRITER = PACKAGE.parent / 'Flat-ES6-Bound-Writer/src/flat/writer/es6/bound'


class WriterResults(unittest.TestCase):
    def test_constructor_call_requires_code(self):
        fixture = (WRITER / 'Es6ConstructorPlanExecution_Test.flat').read_text()
        call = next(line.strip() for line in fixture.splitlines() if 'calls.add(expressions.emit(' in line)
        result = WRITER / 'Es6CodeResult.flat'
        source = '''package flat/writer/es6/bound
class Exception { public construct(String message) {} }
class Es6BackendDiagnostic {}
class Calls { public add(String value) { external js { console.log(#{value}); } } }
class Main { public static main() {
    let calls = Calls()
    let emission = Es6CodeResult("child()")
    CALL
    let failure = Es6CodeResult(null, Es6BackendDiagnostic())
    try { calls.add(failure.requireCode()) }
    catch (Object error) { external js { console.log('rejected'); } }
} }
'''
        expression = call[call.index('expressions.emit('):call.index('TypeConversion[]))') + len('TypeConversion[]))')]
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp, 'Main.flat')
            for kind, statement in [('fixture', call.replace(expression, 'emission')),
                                    ('unchecked', 'calls.add(emission.code)')]:
                main.write_text(source.replace('CALL', statement))
                for i, files in enumerate(((main, result), (result, main))):
                    with self.subTest(kind=kind, first=files[0].name):
                        out = Path(tmp, f'{kind}{i}.js')
                        proc = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', *files, '-target', 'es6',
                                               '-main', 'flat/writer/es6/bound/Main', '-o', out],
                                              cwd=tmp, text=True, capture_output=True, timeout=60)
                        log = proc.stdout + proc.stderr
                        if kind == 'fixture':
                            self.assertEqual(proc.returncode, 0, log[-600:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                             'child()\nrejected\n')
                            continue
                        self.assertNotEqual(proc.returncode, 0)
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'], report)
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.call-no-match')
                        self.assertIn("'add'", record['message'])
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        span = record['range']
                        self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                         (8, 5, 8, 10))

    def test_checked_fragment(self):
        result = WRITER / 'Es6EmissionResult.flat'
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            main.write_text('''package flat/writer/es6/bound
class Exception { public construct(String message) {} }
class Es6ArtifactFragment {}
class Es6BackendDiagnostic {}
class Main { public static main() {
    let payload = Es6ArtifactFragment()
    let actual = Es6EmissionResult(payload).requireFragment()
    external js { console.log(#{payload} === #{actual}); }
    let failure = Es6EmissionResult(null, Es6BackendDiagnostic())
    try { failure.requireFragment() }
    catch (Object error) { external js { console.log('rejected'); } }
} }
''')
            for i, files in enumerate(((main, result), (result, main))):
                out = Path(tmp) / f'{i}.js'
                proc = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', *files, '-target', 'es6',
                                       '-main', 'flat/writer/es6/bound/Main', '-o', out],
                                      cwd=tmp, text=True, capture_output=True, timeout=60)
                self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-600:])
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true\nrejected\n')

    def test_result_alternatives(self):
        for name, field, value in [('Es6AssemblyResult', 'code', '""'),
                                   ('Es6CodeResult', 'code', '""'),
                                   ('Es6EmissionResult', 'fragment', 'Es6ArtifactFragment()'),
                                   ('Es6TypeSectionsResult', 'sections', 'Es6TypeSections()')]:
            source = (WRITER / (name + '.flat')).read_text()
            for strict in (False, True):
                with self.subTest(name=name, strict=strict), tempfile.TemporaryDirectory() as tmp:
                    result = Path(tmp) / (name + '.flat')
                    result.write_text(source.replace('? ' + field, ' ' + field) if strict else source)
                    main = Path(tmp) / 'Main.flat'
                    main.write_text('''package flat/writer/es6/bound
class Exception { public construct(String message) {} }
class Es6ArtifactFragment {}
class Es6TypeSections {}
class Es6BackendDiagnostic {}
class Main { public static main() {
    let payload = VALUE
    let diagnostic = Es6BackendDiagnostic()
    let success = RESULT(payload)
    let failure = RESULT(null, diagnostic)
    let ok = success.FLAG
    let failed = failure.FLAG
    let actual = success.FIELD
    let missing = failure.FIELD
    let error = failure.diagnostic
    external js {
        if (!#{ok} || #{failed} || #{actual} !== #{payload} || #{missing} != null || #{error} !== #{diagnostic}) throw Error('result');
        console.log('ok');
    }
} }
'''.replace('VALUE', value).replace('RESULT', name).replace('FIELD', field)
                                    .replace('FLAG', 'assembled' if name == 'Es6AssemblyResult' else 'emitted'))
                    out = main.with_suffix('.js')
                    proc = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', result, main,
                                           '-target', 'es6', '-main', 'flat/writer/es6/bound/Main', '-o', out],
                                          cwd=tmp, text=True, capture_output=True, timeout=60)
                    log = proc.stdout + proc.stderr
                    if not strict:
                        self.assertEqual(proc.returncode, 0, log[-700:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'ok\n')
                        continue
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertFalse(out.exists())
                    batch = next(json.loads(line) for line in log.splitlines()
                                 if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    record, = batch['records']
                    self.assertEqual(record['code'], 'binding.parameter-null-default')
                    span = record['range']
                    line, text = next((i, s) for i, s in enumerate(result.read_text().splitlines(), 1)
                                      if ' ' + field + ' = null' in s)
                    start = text.index('null') + 1
                    self.assertEqual((span['startLine'], span['startColumn'], span['endColumn']),
                                     (line, start, start + 4))
