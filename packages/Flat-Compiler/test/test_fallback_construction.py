"""A safe call supplies context without eagerly evaluating the fallback."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ARRAY = '''package flat/datastruct/list
class Array<T> {
    public construct() { external js { console.log("new"); } }
    public filter(keep(T x) -> Bool) -> Array<T> { return this }
}
'''
MAIN = '''package flat/datastruct/list
class Main {
    public static run(Array<Int>? input) -> Array<Int> {
        let result = input?.filter({ _ > 0 }) ?: Array()
        return result
    }
    public static main() {
        let item = Array<Int>()
        let kept = run(item)
        let fresh = run(null)
        external js { console.log(#{kept} === #{item}, #{fresh} !== #{item}); }
    }
}
'''


class FallbackConstruction(unittest.TestCase):
    def check(self, main=MAIN, error=None, expected='new\nnew\ntrue true\n'):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Array.flat'
            src.write_text(main)
            ext.write_text(ARRAY)
            for i, order in enumerate(((src, ext), (ext, src))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'flat/datastruct/list/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         expected)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], error[0])
                    self.assertIn(error[1], record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error[2])

    def test_constructor_slot(self):
        source = """package flat/datastruct/list
class Options {
    public construct(Int key, visible Int[] items, Bool verbose = false) {}
}
class Main {
    public static main() {
        let options = Options(1, Array())
        let items = options.items
        external js { console.log(#{items} != null); }
    }
}
"""
        self.check(source, expected='new\ntrue\n')
        self.check(source.replace('Array()', 'Array(true)'),
                   ('type.call-no-match', "'Array'", (7, 34, 7, 45)))
        self.check(source.replace('Array()', 'Array<Bool>()'),
                   ('type.call-no-match', "'Options'", (7, 23, 7, 48)))

    def test_safe_call(self):
        self.check()
        self.check(MAIN.replace('?: Array()', '?: Array<Int>()'))

    def test_incompatible_arguments(self):
        self.check(MAIN.replace('?: Array()', '?: Array<Bool>()'),
                   ('type.binary', 'compatible operands', (4, 22, 4, 63)))
        self.check(MAIN.replace('?: Array()', '?: Array(true)'),
                   ('type.call-no-match', "'Array'", (4, 50, 4, 61)))
        self.check(MAIN.replace('input?.filter({ _ > 0 }) ?: ', ''),
                   ('type.call-no-match', "'Array'", (4, 22, 4, 29)))

    def test_declared_return(self):
        source = MAIN.replace('Array<Int>? input) -> Array<Int>', 'Array<Int>? input) -> Int[]').replace(
            'let result = input?.filter({ _ > 0 }) ?: Array()\n        return result',
            'if (!input) return Array()\n        return input')
        self.check(source)
        self.check(source.replace('return Array()', 'return Array(true)'),
                   ('type.call-no-match', "'Array'", (4, 28, 4, 39)))
        self.check(source.replace('return Array()', 'return Array<Bool>()'),
                   ('type.return', 'return', (4, 28, 4, 41)))
