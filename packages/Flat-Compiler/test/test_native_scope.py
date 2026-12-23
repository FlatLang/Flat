"""Root scopes terminate traversal; child scopes retain their actual parent."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, WRITER

PLAN = WRITER.with_name('Es6NativeNamePlan.flat')
MAIN = '''package probe
class Main {
    public static main() {
        let root = Es6NativeScope()
        let child = Es6NativeScope(root)
        let absent = root.parent == null
        let linked = child.parent == root
        external { console.log(#{absent}, #{linked}); }
    }
}
'''


class NativeScope(unittest.TestCase):
    def check(self, source, expected, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Scope.flat')
            main.write_text(MAIN)
            model.write_text(source)
            for first, second in ((main, model), (model, main)):
                with self.subTest(first=first.name, error=error):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = (run.stdout + run.stderr)[-1300:]
                    if error:
                        self.assertNotEqual(run.returncode, 0)
                        self.assertIn(error, log)
                        self.assertIn('Scope.flat', log)
                        self.assertFalse(out.exists())
                    else:
                        self.assertEqual(run.returncode, 0, log)
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)

    def test_parent(self):
        scope = PLAN.read_text().split('class Es6NativeScope {')[1]
        field = next(line for line in scope.splitlines() if line.endswith(' parent'))
        source = '''package probe
class Es6NativeScope {
FIELD
    public construct(Es6NativeScope? parent = null) { this.parent = parent }
}
'''.replace('FIELD', field)
        self.check(source, 'true true\n')
        self.check(source.replace('Es6NativeScope? parent\n', 'Es6NativeScope parent\n'), None,
                   'Member assignment type mismatch')
