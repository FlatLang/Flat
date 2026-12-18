"""Compile the actual diagnostic parameter declarations with small local stand-ins."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class SummaryMetadata(unittest.TestCase):
    def test_optional_diagnostic_contracts(self):
        summary = (PACKAGE / 'src/flat/compiler/CompilationSummary.flat').read_text()
        for kind, name, value in [('String', 'packageDiagnostic', '"failed"'),
                                  ('ParserDiagnostic', 'parserDiagnostic', 'ParserDiagnostic()'),
                                  ('BindingDiagnostic', 'bindingDiagnostic', 'BindingDiagnostic()')]:
            declaration, = [line.strip().rstrip(',') for line in summary.splitlines()
                            if f' {name} = null' in line]
            for strict in (False, True):
                with self.subTest(name=name, strict=strict), tempfile.TemporaryDirectory() as tmp:
                    param = declaration.replace(kind + '?', kind) if strict else declaration
                    src = Path(tmp) / 'Main.flat'
                    out = src.with_suffix('.js')
                    src.write_text('''package probe
class ParserDiagnostic {}
class BindingDiagnostic {}
class Summary { public construct(PARAM) {} }
class Main { public static main() {
    let diagnostic = VALUE
    let absent = Summary().FIELD
    let supplied = Summary(diagnostic).FIELD
    let empty = Summary(null).FIELD
    external js { if (#{absent} != null || #{empty} != null || #{supplied} !== #{diagnostic}) throw Error('metadata'); console.log('ok'); }
} }
'''.replace('PARAM', param).replace('VALUE', value).replace('FIELD', name))
                    result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                             '-main', 'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=30)
                    log = result.stdout + result.stderr
                    if not strict:
                        self.assertEqual(result.returncode, 0, log[-700:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'ok\n')
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        batch = next(json.loads(line) for line in log.splitlines()
                                     if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        record, = batch['records']
                        self.assertEqual(record['code'], 'binding.parameter-null-default')
                        span = record['range']
                        start = src.read_text().splitlines()[3].index('null') + 1
                        self.assertEqual((span['startLine'], span['startColumn'], span['endColumn']),
                                         (4, start, start + 4))
