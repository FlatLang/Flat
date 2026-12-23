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

    def test_constructor_with_trailing_default(self):
        types = '''package probe
class Item {}
class First extends Item { public construct() { external js { console.log(1); } } }
class Second extends Item { public construct() { external js { console.log(2); } } }
class Batch {
    public construct(Item[] items, Int flag = 7) {
        let size = items.count
        external js { console.log(#{size}, #{flag}); }
    }
}
'''
        source = '''package probe
class Main {
    public static main() { Main().run() }
    public run() {
        if (false) return
        let batch = Batch([First(), ELEMENT])
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            model = Path(tmp) / 'Types.flat'
            model.write_text(types)
            for element in ('Second()', '42', 'null'):
                main.write_text(source.replace('ELEMENT', element))
                for i, files in enumerate(((main, model), (model, main))):
                    with self.subTest(element=element, order=i):
                        out = Path(tmp) / f'{i}-{len(element)}.js'
                        proc = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                              cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = proc.stdout + proc.stderr
                        if element == 'Second()':
                            self.assertEqual(proc.returncode, 0, log[-700:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '1\n2\n2 7\n')
                        else:
                            self.assertNotEqual(proc.returncode, 0)
                            self.assertFalse(out.exists())
                            record, = next(json.loads(line)['records'] for line in log.splitlines()
                                           if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                            self.assertEqual(record['code'], 'type.array-element-conversion')
                            self.assertTrue(main.samefile(record['source']))
                            span = record['range']
                            self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                             (6, 37, 6, 37 + len(element)))

    def test_field_and_getter_order(self):
        self.check_member('element')

    def test_member_access_is_checked(self):
        self.check_member('hidden', 'binding.inaccessible-field')
        self.check_member('missing', 'binding.unresolved-member')


if __name__ == '__main__':
    unittest.main()
