"""Explicit result boxing evidence must replace, not extend, the default set."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, WRITER

MODEL = '''package probe
class CallableSignature { public construct(visible Int id) {} }
class Targets<T> {
    visible var Int number = 0
    public add(T element) { number = 1 }
    public add(Int index, T element) { number = 2 }
}
'''
MAIN = '''package probe
class Main {
    public static check(CallableSignature? resultBoxingConstructor = null) -> Int {
        var Targets<CallableSignature> candidates = Targets<CallableSignature>()
BODY
        return candidates.number
    }
    public static main() {
        let one = check(CallableSignature(7))
        let zero = check()
        external { console.log(#{one}, #{zero}); }
    }
}
'''


class ExpressionBoxing(unittest.TestCase):
    def test_candidate(self):
        writer = WRITER.with_name('Es6ExpressionEmitter.flat').read_text()
        branch = writer.split('var CallableSignature[] candidates = boxingTargets\n')[1].split('        let selected =')[0]
        branch = branch.replace('CallableSignature[]', 'Targets<CallableSignature>()')
        for body in (branch, 'candidates.add(resultBoxingConstructor)', 'candidates.add(false)'):
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                main.write_text(MAIN.replace('BODY', body))
                model.write_text(MODEL)
                for first, second in ((main, model), (model, main)):
                    with self.subTest(first=first.name, body=body):
                        out = first.with_suffix('.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1200:]
                        if body == branch:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '1 0\n')
                        else:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("type.call-no-match: No overload of 'add'", log)
                            self.assertIn('Main.flat:5:', log)
                            self.assertFalse(out.exists())
