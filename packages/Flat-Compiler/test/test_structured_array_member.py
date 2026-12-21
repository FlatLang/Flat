"""Array arguments retain caller scope, access checks and evaluation order."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package probe
class Main {
    public static main() {
        let owner = Main()
        owner.run(Source(42))
    }
    public run(Source source) -> Target {
        if (source.element == 0) return Target([0])
        return Target([source.element, source.next, source.next])
    }
}
'''
TYPES = '''package probe
class Source {
    public construct(visible Int element) {}
    var Int hidden = 7
    visible Int next { get { hidden++; return hidden; } }
}
class Target {
    public construct(native_array Int[] items) {
        external js { console.log(#{items}.join(',')); }
    }
}
'''


class ArrayMemberArgumentTests(unittest.TestCase):
    def check_member(self, member, code=None):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            main.write_text(MAIN.replace('[source.element', '[source.' + member))
            types = Path(tmp) / 'Types.flat'
            types.write_text(TYPES)
            for i, inputs in enumerate(((main, types), (types, main))):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = result.stdout + result.stderr
                if code:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    record, = next(json.loads(line)['records'] for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertEqual(record['code'], code)
                    self.assertTrue(main.samefile(record['source']))
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (9, 24, 9, 31 + len(member)))
                else:
                    self.assertEqual(result.returncode, 0, log[-1200:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42,8,9\n')

    def test_field_and_getter_order(self):
        self.check_member('element')

    def test_member_access_is_checked(self):
        self.check_member('hidden', 'binding.inaccessible-field')
        self.check_member('missing', 'binding.unresolved-member')


if __name__ == '__main__':
    unittest.main()
