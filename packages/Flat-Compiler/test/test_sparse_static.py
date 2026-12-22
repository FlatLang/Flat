"""Sparse static calls infer only from the supplied declaration slots."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
PICK = 'public static pick<T>(T value, Bool flag = false, Int count = 1) -> T { return value; }'
MAIN = '''package probe
class Main {
    public static main() {
        let n = 42
        let result = Util.pick(n, count: 2)
        external js { console.log(#{result}); }
    }
}
'''


class SparseStatic(unittest.TestCase):
    def check(self, methods=PICK, main=MAIN, output='42\n', error=None):
        with tempfile.TemporaryDirectory() as tmp:
            owner, caller = Path(tmp, 'Util.flat'), Path(tmp, 'Main.flat')
            owner.write_text('package probe\nclass Util {\n' + methods + '\n}\n')
            caller.write_text(main)
            for first, second in ((caller, owner), (owner, caller)):
                with self.subTest(first=first.name, methods=methods):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', CLI, first, second, '-target', 'es6',
                                          '-main', 'probe/Main', '-o', out], cwd=tmp,
                                         capture_output=True, text=True, timeout=60)
                    log = run.stdout + run.stderr
                    if not error:
                        self.assertEqual(run.returncode, 0, log[-1200:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), output)
                        continue
                    self.assertEqual(run.returncode, 1, log[-1200:])
                    self.assertFalse(out.exists())
                    report, = (json.loads(line) for line in log.splitlines()
                               if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    self.assertEqual(report['diagnosticCount'], 1)
                    record, = report['records']
                    self.assertEqual(record['code'], error, record)
                    self.assertEqual(record['source'], str(caller.resolve()))
                    span = record['range']
                    self.assertEqual((span['startLine'], span['endLine']), (5, 5))
                    if error == 'binding.reified-argument':
                        self.assertEqual(record['message'], 'Missing reified argument for Pattern.E')
                        self.assertEqual((span['startColumn'], span['endColumn']), (56, 68))
                    else:
                        self.assertIn("'pick'", record['message'])
                        self.assertEqual((span['startColumn'], span['endColumn']),
                                         (22, main.splitlines()[4].index(')') + 2))

    def test_inferred(self):
        self.check()

    def test_evaluation_order(self):
        methods = '''public static mark(Int x) -> Int {
    external js { console.log(#{x}); }
    return x
}
public static pick<T>(T value, Int gap = mark(3), Int count = 1) -> T {
    external js { console.log(#{gap}, #{count}); }
    return value
}'''
        self.check(methods, MAIN.replace('n, count: 2', 'count: Util.mark(1), value: Util.mark(2)'),
                   '1\n2\n3\n3 1\n2\n')

    def test_no_invented_evidence(self):
        missing = PICK.replace('<T>', '<T, U>').replace('Bool flag = false', 'U? flag = null')
        wrong = PICK.replace('Int count = 1', 'Bool count = true')
        for method in (missing, wrong):
            self.check(method, error='type.call-no-match')
        self.check(PICK.replace('Int count = 1', 'T count = value'),
                   MAIN.replace('count: 2', 'count: true'), error='type.call-no-match')
        self.check(PICK, MAIN.replace('pick(n', 'pick(null'), error='type.call-no-match')

    def test_erased_token(self):
        self.check(main='''package probe
class Node {}
class Pattern<reified E extends Node> {}
class Main {
    public static bad<T>(T n) { let result = Util.pick(Pattern<T>(), count: 2); }
    public static main() {}
}
''', error='binding.reified-argument')

    def test_ambiguous(self):
        self.check(PICK + '\n' + PICK.replace('Bool flag = false', 'Int flag = 0'),
                   error='type.call-ambiguous')
