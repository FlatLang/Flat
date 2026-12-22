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
    def test_owner(self):
        writer = WRITER.with_name('Es6ExpressionEmitter.flat').read_text()
        predicate = writer.split('    matchesBoxing(')[-1].split('\n    }')[0]
        if '    matchesBoxing(' in writer:
            body = predicate.split('-> Bool {', 1)[1]
        else:
            body = 'return ' + writer.split('candidates.filter((candidate) => ')[1].split(')\n        if (selected.count')[0]
        model = '''package probe
class SemanticType { public construct(visible Int id) {} public value() -> Int { return id } }
class Kind { visible String value => "constructor" }
class Inputs { public construct(visible SemanticType first) {} visible Int count => 1 }
class Candidate {
    public construct(visible SemanticType? ownerType, visible SemanticType returnType) {}
    visible Kind callableKind => Kind()
    visible Bool asyncFunction => false
    visible Int optionalParameterCount => 0
    public parameterTypes() -> Inputs { return Inputs(SemanticType(7)) }
}
'''
        source = '''package probe
class Main {
    public static check(Candidate candidate, SemanticType concreteType) -> Bool {
BODY
    }
    public static main() {
        let t = SemanticType(7)
        let ok = check(Candidate(t, t), t)
        let missing = check(Candidate(null, t), t)
        let wrong = check(Candidate(t, SemanticType(8)), t)
        external { console.log(#{ok}, #{missing}, #{wrong}); }
    }
}
'''
        for invalid in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                main, types = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                types.write_text(model)
                main.write_text(source.replace('BODY', 'return candidate.ownerType.value() == 7' if invalid else body))
                for first, second in ((main, types), (types, main)):
                    with self.subTest(first=first.name, invalid=invalid):
                        out = first.with_suffix('.js')
                        run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (run.stdout + run.stderr)[-1000:]
                        if invalid:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("type.call-no-match: No overload of 'value'", log)
                            self.assertIn('Main.flat:4:', log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true false false\n')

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
