"""Compile visible typed setters in both declaration orders."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MODEL = '''package probe
class Item { public construct(visible Int id) {} }
class Box {
    var Item? stored
    visible Item? item {
        get { external { console.log("get"); } return stored }
        set(Item next) { external { console.log("set"); } stored = next }
    }
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let b = Box()
        BODY
    }
}
'''


class TypedProperty(unittest.TestCase):
    def check(self, body, model=MODEL, error=None, span=None, *, string=None, message=None,
              expected='get\nset\nget\ntrue true\n'):
        for reverse in (False, True):
            with self.subTest(body=body, model=model, reverse=reverse), tempfile.TemporaryDirectory() as tmp:
                main, box, out = (Path(tmp, name) for name in ('Main.flat', 'Box.flat', 'out.js'))
                main.write_text(MAIN.replace('BODY', body))
                box.write_text(model)
                files = [box, main] if reverse else [main, box]
                if string:
                    text = Path(tmp, 'String.flat')
                    text.write_text(string)
                    files.insert(0 if reverse else len(files), text)
                run = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                     cwd=tmp, text=True, capture_output=True, timeout=90)
                log = run.stdout + run.stderr
                if not error:
                    self.assertEqual(run.returncode, 0, log[-700:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)
                    continue
                self.assertEqual(run.returncode, 1, log[-700:])
                self.assertFalse(list(Path(tmp).glob('out.js*')))
                report = next(json.loads(row) for row in log.splitlines() if 'diagnostics.v1' in row)
                self.assertTrue(report['cleanupSettled'] and report['complete'], report)
                record, = report['records']
                self.assertEqual(record['code'], error)
                self.assertEqual(report['diagnosticCount'], 1)
                self.assertFalse(report['cancelled'])
                if message is not None:
                    self.assertEqual(record['message'], message)
                if error == 'binding.read-only-property':
                    self.assertEqual(record['message'], "Cannot assign read-only property 'score'")
                line, start, end, first, last = span
                self.assertEqual(Path(record['source']).resolve(), (main if line == 5 else box).resolve())
                self.assertEqual(record['range'], dict(startLine=line, startColumn=start, endLine=line,
                                                       endColumn=end, startTokenIndex=first, endTokenIndex=last))

    def test_read_only_property(self):
        for modifier, owner in (('', 'b'), ('static ', 'Box')):
            model = 'package probe\nclass Box { visible ' + modifier + 'Int score { get { return 3 } } }'
            self.check(f'let n = {owner}.score; external {{ console.log(#{{n}}); }}', model, expected='3\n')
            span = (5, 9, 15 + len(owner), 17, 20)
            self.check(f'{owner}.score = 7', model, 'binding.read-only-property', span)
            self.check(f'{owner}.other = 7', model, 'binding.unresolved-member', span)
            wrong = 'b' if modifier else 'Box'
            self.check(f'{wrong}.score = 7', model, 'binding.unresolved-member',
                       (5, 9, 15 + len(wrong), 17, 20))
            storage = 'package probe\nclass Box { private var ' + modifier + 'Int score = 1 }'
            self.check(f'{owner}.score = 7', storage, 'binding.inaccessible-field', span)

    def test_inherited_getter_only(self):
        model = '''package probe
class Base { visible Int score { get { return 3 } } }
class Box extends Base {}'''
        self.check('let n = b.score; external { console.log(#{n}); }', model, expected='3\n')
        self.check('b.score = 7', model, 'binding.read-only-property', (5, 9, 16, 17, 20))

    def test_setter_mismatch_is_not_read_only(self):
        # The argument matches the getter result, not the setter input.
        for name, modifier, owner in (('Box', 'visible', 'b'), ('Base', 'visible', 'b'),
                                      ('Box', 'public var static', 'Box')):
            model = '''package probe
class NAME {
    MODIFIER Int score {
        get { return 3 }
        set(Bool next) { external { console.log("set", #{next}); } }
    }
}
'''.replace('NAME', name).replace('MODIFIER', modifier)
            if name == 'Base':
                model += 'class Box extends Base {}'
            self.check(f'{owner}.score = true', model, expected='set true\n')
            self.check(f'{owner}.score = 7', model, 'type.call-no-match', (5, 9, 19 + len(owner), 17, 22),
                       message="No overload of 'score=' accepts the supplied receiver and arguments")

    def test_independent_types(self):
        self.check('let a = b.item; let x = Item(7); b.item = x; let c = b.item; '
                   'external { console.log(#{a} === null, #{c} === #{x}); }',
                   MODEL.replace('stored\n', 'stored = null\n'))
        self.check('let Item x = b.item', error='binding.local-initializer-type', span=(5, 9, 28, 17, 24))
        self.check('let x = b.item.id', error='binding.unresolved-member', span=(5, 17, 26, 20, 25))
        self.check('b.item = null', error='type.call-no-match', span=(5, 9, 22, 17, 22))
        self.check('b.item = Box()', error='type.call-no-match', span=(5, 9, 23, 17, 24))

    def test_package_source_fallback(self):
        source = (CLI.parents[3] / 'Airship/src/flat/airship/Package.flat').read_text()
        start = source.index('    visible HashMap<String, PackageSource> sources\n')
        props = source[source.index('\n', start):source.index('    public construct', start)]
        model = '''package probe
class PackageSource {}
class Store {
    public construct() { external { this.entries = {}; } }
    public containsKey(String key) -> Bool {
        external { return #{key.text} in this.entries; }
        return false
    }
    this[String key] -> PackageSource? {
        get { external { return this.entries[#{key.text}] ?? null; } return null }
        set(PackageSource value) { external { console.log("set", #{key.text}); this.entries[#{key.text}] = #{value}; } }
    }
}
class Box {
    visible Store sources = Store()
''' + props + '}'
        string = 'package flat\nclass String { public construct(visible native String text) {} }'
        self.check('''let empty = b.defaultSource
        let missingMain = b.mainSource
        let m = PackageSource()
        let t = PackageSource()
        b.mainSource = m
        let missingTest = b.testSource
        let mainOnly = b.defaultSource
        b.testSource = t
        let both = b.defaultSource
        let test = b.testSource
        let other = Box()
        other.testSource = t
        let testOnly = other.defaultSource
        external {
            console.log(#{empty} === null, #{missingMain} === null, #{missingTest} === null,
                        #{mainOnly} === #{m}, #{both} === #{m}, #{test} === #{t}, #{testOnly} === #{t});
        }''', model, string=string, expected='set main\nset test\nset test\ntrue true true true true true true\n')
        for prop in ('mainSource', 'testSource'):
            for rhs, end, last in [('null', 28, 22), ('Box()', 29, 24)]:
                self.check(f'b.{prop} = {rhs}', model, 'type.call-no-match', (5, 9, end, 17, last), string=string)

    def test_mutable_block_writes(self):
        for modifier in ('var', 'visible var', 'public var', 'var static', 'public var static'):
            target = 'Box' if 'static' in modifier else 'b'
            for setter, name in [('set', 'value'), ('set(Int next)', 'next')]:
                model = f'''package probe
class Box {{
    {modifier} Int score {{
        get {{ return 1 }}
        {setter} {{ external js {{ console.log('set', #{{{name}}}); }} }}
    }}
    public assign(Box b) {{ {target}.score = 3 }}
}}
'''
                self.check(f'b.assign(b); {target}.score = 7', model, expected='set 3\nset 7\n')

    def test_headers(self):
        setter = MODEL.splitlines()[6].strip()
        for header, span in [('set() {}', (7, 9, 16, 36, 40)), ('set(Item) {}', (7, 9, 20, 36, 41)),
                             ('set(Item a, Item b) {}', (7, 9, 30, 36, 45))]:
            self.check('', MODEL.replace(setter, header), 'invalid-braced-member', span)
        for header, span in [('set {}', (7, 13, 14, 37, 38)), ('get {}', (7, 9, 12, 36, 37)),
                             ('set(Item a) {} set(Item b) {}', (7, 24, 27, 43, 44))]:
            self.check('', MODEL.replace(setter, header), 'invalid-class-syntax', span)
        for modifier in ('visible lazy', 'visible static'):
            self.check('', MODEL.replace('visible Item?', modifier + ' Item?'),
                       'invalid-class-syntax', (7, 9, 12, 37, 38))
        for modifier, first in [('var', 36), ('visible var', 37), ('public var static', 38)]:
            model = MODEL.replace('visible Item?', modifier + ' Item?')
            target = 'b'
            if 'static' in modifier:
                target = 'Box'
                model = model.replace('return stored', 'return null').replace('stored = next', '')
            self.check(f'{target}.item = null', model, 'type.call-no-match', (5, 9, 21 + len(target), 17, 22))
            self.check('', model.replace('set(Item next)', 'set(Item)'), 'invalid-braced-member',
                       (7, 9, 20, first, first + 5))


if __name__ == '__main__':
    unittest.main()
