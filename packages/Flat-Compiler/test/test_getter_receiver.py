"""Implicit property receivers are values, including around named calls."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TEXT = '''package probe
class Text {
    public construct(visible Int count) {}
    public slice(Int start = 0, Int end = 0) -> Int { return count + start + end }
}
'''
MAIN = '''package probe
class Main {
    visible Text name => Text(7)
    visible Int result => EXPR
    public static main() {
        let n = Main().result
        external js { console.log(#{n}); }
    }
}
'''


class GetterReceiver(unittest.TestCase):
    def check(self, expr, output=None, error=None, main=MAIN):
        with tempfile.TemporaryDirectory() as tmp:
            src, text = Path(tmp) / 'Main.flat', Path(tmp) / 'Text.flat'
            src.write_text(main.replace('EXPR', expr))
            text.write_text(TEXT)
            for i, order in enumerate(((src, text), (text, src))):
                with self.subTest(expr=expr, first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         f'{output}\n')
                        continue
                    self.assertEqual(result.returncode, 1)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    code, message, end, last = error
                    self.assertEqual(record['code'], code)
                    self.assertIn(message, record['message'])
                    self.assertEqual(Path(record['source']).resolve(), src.resolve())
                    self.assertEqual(record['range'], dict(startLine=4, endLine=4, startColumn=27,
                                                           endColumn=end, startTokenIndex=17, endTokenIndex=last))

    def test_getter(self):
        for prefix in ('', 'this.'):
            self.check(prefix + 'name.slice(3)', 10)
            self.check(prefix + 'name.slice(end: 3)', 10)
            self.check(prefix + 'name.slice(name.slice(end: name.count))', 21)

    def test_parameter_shadows_getter(self):
        main = MAIN.replace('visible Int result => EXPR',
                            'public read(Text name) -> Int { return EXPR }').replace('Main().result', 'Main().read(Text(11))')
        self.check('name.slice(name.slice(end: name.count))', 33, main=main)

    def test_getter_before_same_named_class(self):
        main = MAIN + 'class name { public static slice(Int start) -> Int { return 99 } }\n'
        self.check('name.slice(3)', 10, main=main)

    def test_generic_owner(self):
        main = MAIN.replace('class Main {', 'class Reader<T> {').replace(
            '    public static main()', '}\nclass Main { public static main()').replace(
            'Main().result', 'Reader<Int>().result')
        self.check('name.slice(3)', 10, main=main)

    def test_rejected(self):
        self.check('missing.slice(3)', error=('binding.type-unresolved', 'missing', 43, 23))
        self.check('missing.slice(end: 3)', error=('binding.unresolved-reference', "'missing'", 34, 18))
        self.check('name.slice(end: true)', error=('type.call-no-match', "'slice'", 48, 25))
        self.check('name.slice(bad: 3)', error=('type.call-no-match', "'slice'", 45, 25))
