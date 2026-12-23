"""Strict constructor storage reports the RHS, independent of source order."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SCOPE = '''package probe
class Scope {
    visible Scope parent
    public construct(Scope? parent = null) {
        this.parent = parent
    }
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let root = Scope()
        let child = Scope(root)
        let linked = child.parent == root
        external js { console.log(#{linked}); }
    }
}
'''


class MemberAssignmentDiagnostic(unittest.TestCase):
    def test_constructor_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            main, scope = Path(tmp, 'Main.flat'), Path(tmp, 'Scope.flat')
            main.write_text(MAIN)
            for nullable in (False, True):
                scope.write_text(SCOPE.replace('visible Scope', 'visible Scope?') if nullable else SCOPE)
                for first, second in ((main, scope), (scope, main)):
                    with self.subTest(nullable=nullable, first=first.name):
                        out = Path(tmp, f'{first.stem}-{nullable}.js')
                        result = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main',
                                                 'probe/Main', '-o', out], cwd=tmp, text=True,
                                                capture_output=True, timeout=60)
                        log = result.stdout + result.stderr
                        if nullable:
                            self.assertEqual(result.returncode, 0, log[-1000:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                             'true\n')
                            continue
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'], report)
                        record, = report['records']
                        self.assertEqual(record['code'], 'binding.member-assignment-type')
                        self.assertEqual(record['message'], 'Member assignment type mismatch')
                        self.assertEqual(Path(record['source']).resolve(), scope.resolve())
                        self.assertEqual(record['range'], dict(startLine=5, startColumn=23, endLine=5,
                                                               endColumn=29, startTokenIndex=22, endTokenIndex=23))
