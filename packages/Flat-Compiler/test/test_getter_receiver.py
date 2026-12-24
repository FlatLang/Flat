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


BASE = '''package probe
class Base {
    visible Text name => Text(7)
}
'''
CHILD = MAIN.replace('class Main {\n    visible Text name => Text(7)', 'class Main extends Base {')


class GetterReceiver(unittest.TestCase):
    def check(self, expr, output=None, error=None, main=MAIN, base=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, text = Path(tmp) / 'Main.flat', Path(tmp) / 'Text.flat'
            src.write_text(main.replace('EXPR', expr))
            text.write_text(TEXT)
            files = [src, text]
            if base:
                parent = Path(tmp) / 'Base.flat'
                parent.write_text(base)
                files.append(parent)
            for i, order in enumerate((files, files[::-1])):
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
                    self.assertFalse(Path(str(out) + ".flat-incremental.json").exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    code, message, end, last = error
                    self.assertEqual(record['code'], code)
                    self.assertIn(message, record['message'])
                    self.assertEqual(Path(record['source']).resolve(), src.resolve())
                    line, start = (3, 11) if base else (4, 17)
                    self.assertEqual(record['range'], dict(startLine=line, endLine=line, startColumn=27,
                                                           endColumn=end, startTokenIndex=start, endTokenIndex=last))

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

    def test_inherited(self):
        for expr, output in [('name.slice(3)', 10), ('name.slice(end: 3)', 10),
                             ('this.name.slice(3)', 10), ('name.slice(name.slice(end: name.count))', 21)]:
            self.check(expr, output, main=CHILD, base=BASE)
        collision = CHILD + 'class name { public static slice(Int start) -> Int { return 99 } }\n'
        self.check('name.slice(3)', 10, main=collision, base=BASE)
        self.check('name.slice(3)', 99, main=collision.replace('visible Int result', 'static Int result').replace(
            'Main().result', 'Main.result'), base=BASE)
        shadow = CHILD.replace('visible Int result => EXPR', 'public read(Text name) -> Int { return EXPR }').replace(
            'Main().result', 'Main().read(Text(11))')
        self.check('name.slice(3)', 14, main=shadow, base=BASE)

    def test_inherited_modifier_order(self):
        collision = CHILD + 'class name { public static slice(Int start) -> Int { return 99 } }\n'
        for modifier, expected in [('override public', 10), ('public override', 10),
                                   ('override private', 99), ('static public', 99)]:
            with self.subTest(modifier=modifier):
                self.check('name.slice(3)', expected, main=collision, base=BASE.replace('visible', modifier))
        duplicate = BASE.replace('Text(7)', 'Text(7)\n    override public Text name => Text(8)')
        self.check('name.slice(3)', error=('binding.ambiguous-member', "'name'", 31, 12),
                   main=collision, base=duplicate)

    def test_inherited_override_and_ambiguity(self):
        override = CHILD.replace('extends Base {', 'extends Base {\n    override visible Text name => Text(12)')
        self.check('name.slice(3)', 15, main=override, base=BASE)
        duplicate = BASE.replace('Text(7)', 'Text(7)\n    visible Text name => Text(8)')
        self.check('name.slice(3)', error=('binding.ambiguous-member', "'name'", 31, 12),
                   main=CHILD, base=duplicate)

    def test_inherited_generic(self):
        base = 'package probe\nclass Base<A,B> { public construct(visible B item) {} visible B name => item }\n'
        child = CHILD.replace('extends Base {', 'extends Base<Bool,Text> {\n    public construct() => super(Text(7))')
        self.check('name.slice(3)', 10, main=child, base=base)

        generic = '''package probe
class Child<T> extends Base<Bool,T> {
    public construct(T input) => super(input)
    visible T result => EXPR
}
class Main {
    public static main() {
        let n = Child<Text>(Text(7)).result.slice(3)
        external js { console.log(#{n}); }
    }
}
'''
        self.check('name', 10, main=generic, base=base)

    def test_inherited_rejected(self):
        self.check('name.slice(end: true)', error=('type.call-no-match', "'slice'", 48, 19), main=CHILD, base=BASE)
        self.check('name.slice(bad: 3)', error=('type.call-no-match', "'slice'", 45, 19), main=CHILD, base=BASE)
        for hidden in (BASE.replace('visible ', ''), BASE.replace('visible Text name', 'public name() -> Text')):
            self.check('name.slice(3)', error=('binding.type-unresolved', 'name', 40, 17), main=CHILD, base=hidden)
            self.check('name.slice(end: 3)', error=('binding.unresolved-reference', "'name'", 31, 12),
                       main=CHILD, base=hidden)

    def test_rejected(self):
        self.check('missing.slice(3)', error=('binding.type-unresolved', 'missing', 43, 23))
        self.check('missing.slice(end: 3)', error=('binding.unresolved-reference', "'missing'", 34, 18))
        self.check('name.slice(end: true)', error=('type.call-no-match', "'slice'", 48, 25))
        self.check('name.slice(bad: 3)', error=('type.call-no-match', "'slice'", 45, 25))
