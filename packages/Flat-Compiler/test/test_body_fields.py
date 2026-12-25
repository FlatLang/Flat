"""Reduced method bodies see declared and inherited fields, not published extras."""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_array_signatures import BINDER
from test_constructor_text import CLI

MAIN = '''package probe
class Main { public static main() {
    let binder = Scope()
    let reduced = binder.read(false)
    let structured = binder.read(true)
    external { console.log(#{reduced}, #{structured}); }
} }
'''
MODEL = '''package probe
class BoundFieldUnit { public construct(visible Int id) {} }
class Scope {
    public read(Bool structured) -> Int {
        let fields = [BoundFieldUnit(4)]
        let inheritedFields = [BoundFieldUnit(2)]
OUTER
        allFields.add(BoundFieldUnit(7))
        if (structured) {
            return allFields.count
        } else {
INNER
            return OPAQUE[0].id * 10 + RETURN[1].id + RETURN.count
        }
    }
}
'''


def model():
    body = BINDER.read_text().split('    bindMethodBody(', 1)[1].split('\n    }', 1)[0]
    outer = body[body.index('        let allFields ='):body.index('        let ownerFields =')]
    reduced = body.split('statements.addAll(retypeReturns(bound, returnType))', 1)[1].split('} else {', 1)[1]
    inner = reduced.split('for (statement in syntaxStatements)', 1)[0]
    opaque = re.search(r'receiver, (\w+), constructors, publishedFields', reduced)[1]
    returned = re.search(r'returnSource, receiver, (\w+), opaqueLocals', reduced)[1]
    source = MODEL.replace('OUTER', outer).replace('INNER', inner).replace('OPAQUE', opaque).replace('RETURN', returned)
    # The reduced fixture has singleton inputs and no Flat-Core array extensions.
    return re.sub(r'\.addAll\((\w+)\)', r'.add(\1[0])', source)


class BodyFields(unittest.TestCase):
    def test_field_sets(self):
        source = model()
        for duplicate in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                main, scope = Path(tmp, 'Main.flat'), Path(tmp, 'Scope.flat')
                main.write_text(MAIN)
                scope.write_text(source.replace('if (structured)', 'let allFields = BoundFieldUnit[]\n        if (structured)') if duplicate else source)
                for files in ((main, scope), (scope, main)):
                    with self.subTest(first=files[0].name, duplicate=duplicate):
                        out = files[0].with_suffix('.js')
                        run = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                             cwd=tmp, capture_output=True, text=True, timeout=90)
                        log = run.stdout + run.stderr
                        if duplicate:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertIn("Duplicate local 'allFields'", log)
                            self.assertFalse(out.exists())
                        else:
                            self.assertEqual(run.returncode, 0, log[-700:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '44 3\n')
