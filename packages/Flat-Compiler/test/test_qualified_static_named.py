"""Qualified static label selection through the public ES6 driver."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(os.environ.get('FLATC_SCRIPT', Path(__file__).resolve().parents[1] / 'dist/es6/index.js')).resolve()
OWNER = '''package probe
class TypeConversions {
    public static classify(Int a, Int b, Bool explicit = false, Main? hierarchy = null) -> Int {
        if (explicit) return -1
        if (hierarchy) return a + b
        return 0
    }
    public static select(Int a, Int skipped = a, Int b = 0, Int c = 0) -> Int {
        return skipped * 100 + b * 10 + c
    }
    public static choose(Int a, Bool flag = true) -> Int => a
    public static choose(Bool a, Bool flag = true) -> Int => 0
}
'''
CALL = 'TypeConversions.classify(40, 2, hierarchy: hierarchy)'
MAIN = '''package probe
class Local {
    public choose(Int a) -> Int => a + 1
}
class Main {
    static mark(Int n) -> Int {
        external js { console.log(#{n}); }
        return n
    }
    static shadow(Local TypeConversions) -> Int => TypeConversions.choose(a: 6)
    static check(Main? hierarchy) -> Int {
        return TypeConversions.classify(40, 2, hierarchy: hierarchy)
    }
    public static main() {
        let present = check(Main())
        let absent = check(null)
        let selected = TypeConversions.select(mark(1), c: mark(3), b: mark(2))
        let typed = TypeConversions.choose(a: 5)
        let local = shadow(Local())
        external js { console.log(#{present}, #{absent}, #{selected}, #{typed}, #{local}); }
    }
}
'''


class QualifiedStaticTests(unittest.TestCase):
    def check_call(self, call=CALL, error=None, span=None, program=MAIN):
        with tempfile.TemporaryDirectory() as tmp:
            owner, main = (Path(tmp) / name for name in ('TypeConversions.flat', 'Main.flat'))
            owner.write_text(OWNER)
            source = program.replace(CALL, call)
            main.write_text(source)
            for i, inputs in enumerate(((owner, main), (main, owner))):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', COMPILER, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, text=True, capture_output=True, timeout=60)
                log = result.stdout + result.stderr
                if not error:
                    self.assertEqual(result.returncode, 0, log[-1200:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '1\n3\n2\n42 0 123 5 7\n')
                    continue
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out.exists())
                record, = next(json.loads(line)['records'] for line in log.splitlines()
                               if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                self.assertEqual(record['code'], error)
                self.assertTrue(main.samefile(record['source']))
                r = record['range']
                self.assertEqual(r['startLine'], r['endLine'])
                self.assertEqual(source.splitlines()[r['startLine'] - 1][r['startColumn'] - 1:r['endColumn'] - 1], span)

    def test_defaults_order_overloads_and_shadowing(self):
        self.check_call()

    def test_structured_return(self):
        program = MAIN.replace('return ' + CALL, 'let n = 40; if (n == 0) return 0; return ' + CALL)
        call = CALL.replace('40', 'n')
        self.check_call(call, program=program)
        for invalid, span in [('wrong: hierarchy', 'wrong: hierarchy'), ('hierarchy: false', 'false'),
                              ('a: 3', 'a: 3')]:
            self.check_call(call.replace('hierarchy: hierarchy', invalid), 'type.call-no-match', span, program)

    def test_rejected_inputs(self):
        for args, code, span in [
            ('40, 2, wrong: hierarchy', 'type.call-no-match', 'wrong: hierarchy'),
            ('40, 2, a: 3', 'type.call-no-match', 'a: 3'),
            ('40, 2, hierarchy: false', 'type.call-no-match', 'false'),
            ('40, 2, hierarchy: missing', 'binding.unresolved-reference', 'missing'),
            ('40, hierarchy: hierarchy', 'type.call-no-match', None),
        ]:
            with self.subTest(args=args):
                call = f'TypeConversions.classify({args})'
                self.check_call(call, code, span or call)


if __name__ == '__main__':
    unittest.main()
