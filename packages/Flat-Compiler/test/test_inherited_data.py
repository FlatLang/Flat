"""Implicit data constructors forward inherited slots without changing ownership."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCES = {
    'Location': 'package positions\ndata class Location { visible Int line }',
    'Lexeme': '''package model
import positions/Location
data class Lexeme {
    visible String value
    visible data_tostring_ignore Location location
    public data_ignore var Int cached
}
''',
    'Token': 'package model\ndata class Token extends Lexeme { visible Int type }',
    'Main': '''package probe
import model/Token
import positions/Location
class Main {
    public static main() {
        let token = Token(value: "word", type: 7, location: Location(line: 3))
        let second = Token("next", Location(5), 9)
        let empty = Token(type: 11)
        let a = token.value
        let b = token.location.line
        let c = token.type
        let d = second.value
        let e = second.location.line
        let f = second.type
        let g = empty.location
        let h = empty.type
        external js { console.log(#{a}, #{b}, #{c}, #{d}, #{e}, #{f}, #{g} === null, #{h}); }
    }
}
''',
}


class InheritedData(unittest.TestCase):
    def check(self, sources, error=None, expected='word 3 7 next 5 9 true 11\n'):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, text in sources.items():
                path = Path(tmp, name + '.flat')
                path.parent.mkdir(exist_ok=True)
                path.write_text(text)
                files.append(path)
            for i, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{i}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                        if isinstance(error, str):
                            self.assertIn(error, report['terminalFailure'])
                            continue
                        self.assertTrue(report['complete'], log[-650:])
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.call-no-match')
                        self.assertEqual(Path(record['source']).resolve(), files[-1].resolve())
                        self.assertEqual(record['range'], error)
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         expected)

    def test_inherited_storage_does_not_rebind_parent_default(self):
        # Java synthesizes the child's size input from storage, not from Parent's default.
        sources = {
            'Parent': '''package model
data class Parent {
    visible Int size
    public construct(Int size = 42) { this.size = size }
}
''',
            'Child': 'package model\ndata class Child extends Parent { visible Int id }',
            'Main': '''package probe
import model/Parent
import model/Child
class Main {
    public static main() {
        let parent = Parent()
        let child = Child(id: 7)
        let named = Child(id: 8, size: 11)
        let positional = Child(13, 9)
        let a = parent.size
        let b = child.size
        let c = child.id
        let d = named.size
        let e = named.id
        let f = positional.size
        let g = positional.id
        external js { console.log(#{a}, #{b}, #{c}, #{d}, #{e}, #{f}, #{g}); }
    }
}
''',
        }
        expected = '42 0 7 11 8 13 9\n'
        self.check(sources, expected=expected)

        sources['original/Defaults'] = 'package original\nclass Defaults { public static amount() -> Int { return 42 } }'
        sources['Parent'] = sources['Parent'].replace('data class', 'import original/Defaults\ndata class').replace(
            'size = 42', 'size = Defaults.amount()')
        with self.subTest(scope='parent-only'):
            self.check(sources, expected=expected)

        sources['other/Defaults'] = 'package other\nclass Defaults { public static amount() -> Int { return 99 } }'
        sources['Child'] = sources['Child'].replace('data class', 'import other/Defaults\ndata class')
        with self.subTest(scope='shadowed'):
            self.check(sources, expected=expected)

    def test_explicit_data_parent(self):
        parent = SOURCES['Lexeme'].replace('public data_ignore var Int cached', '''public data_ignore var Int cached
    public construct(String value, Location location) {
        this.value = value
        this.location = location
        external js { console.log('parent'); }
    }''')
        sources = dict(SOURCES, Lexeme=parent)
        self.check(sources, expected='parent\nparent\nparent\nword 3 7 next 5 9 true 11\n')
        for args, column, token in [('true, Location(5), 9', 49, 55), ('"next", 1, 9', 41, 52),
                                    ('"next", Location(5), false', 55, 55), ('"next", Location(5), 9, 0', 54, 57)]:
            with self.subTest(args=args):
                main = SOURCES['Main'].replace('"next", Location(5), 9', args)
                self.check(dict(sources, Main=main), dict(startLine=7, startColumn=22, endLine=7,
                                                         endColumn=column, startTokenIndex=44, endTokenIndex=token))

    def test_named_and_positional(self):
        self.check(SOURCES)

    def test_invalid_inputs(self):
        for args, column, token in [('true, Location(5), 9', 49, 55), ('"next", 1, 9', 41, 52),
                                    ('"next", Location(5), false', 55, 55), ('"next", Location(5), 9, 0', 54, 57)]:
            with self.subTest(args=args):
                main = SOURCES['Main'].replace('"next", Location(5), 9', args)
                self.check(dict(SOURCES, Main=main), dict(startLine=7, startColumn=22, endLine=7,
                                                         endColumn=column, startTokenIndex=44, endTokenIndex=token))

    def test_non_inputs_and_explicit_constructors(self):
        failure = "No overload of 'Token' accepts the supplied receiver and arguments"
        for args in ('cached: 7', 'location: 1'):
            with self.subTest(args=args):
                self.check(dict(SOURCES, Main=SOURCES['Main'].replace('"next", Location(5), 9', args)), failure)
        self.check(dict(SOURCES, Token=SOURCES['Token'].replace('data class', 'class')), failure)
        self.check(dict(SOURCES, Token=SOURCES['Token'].replace('visible Int type',
                                                               'public construct(visible Int type) {}')), failure)

    def test_forward_initialized_input(self):
        self.check({
            'Parent': '''package probe
data class Parent {
    visible Int value = mark()
    public static mark() -> Int { external js { console.log('parent'); } return 41 }
}
''',
            'Child': '''package probe
data class Child extends Parent {
    visible Int other = childMark()
    public static childMark() -> Int { external js { console.log('child'); } return 42 }
}
''',
            'Main': '''package probe
class Main {
    public static main() {
        let a = Child().value
        let b = Child(value: 8).value
        let c = Child(other: 9).value
        external js { console.log(#{a}, #{b}, #{c}); }
    }
}
''',
        }, expected='parent\nchild\nchild\nparent\n41 8 41\n')

    def test_nullable_factory_default(self):
        sources = {
            'Base': 'package probe\nclass Base {}',
            'Derived': 'package probe\nclass Derived extends Base {}',
            'Parent': '''package probe
data class Parent {
    visible Base? value = make()
    public static make() -> Derived { external js { console.log('make'); } return Derived() }
}
''',
            'Child': 'package probe\ndata class Child extends Parent { visible Int n }',
            'Main': '''package probe
class Main {
    public static main() {
        let a = Parent().value
        let b = Parent(value: null).value
        let c = Child(n: 1).value
        let d = Child(value: null).value
        let supplied = Derived()
        let e = Child(value: supplied).value
        external js { console.log(#{a} !== #{c}, #{b} === null, #{d} === null, #{e} === #{supplied}); }
    }
}
''',
        }
        self.check(sources, expected='make\nmake\ntrue true true true\n')
        invalid = dict(sources, Derived='package probe\nclass Derived {}',
                       Main=sources['Main'].replace('let supplied = Derived()', 'let supplied = Base()'))
        self.check(invalid, 'type.primitive-conversion')

    def test_derived_storage_after_explicit_overloads(self):
        sources = {
            'Parent': '''package model
data class Parent {
    visible Int id
    public construct(Int id) { this.id = id }
}
''',
            'Child': '''package model
data class Child extends Parent {
    visible Int code
    public construct(Bool flag) {
        super(10)
        this.code = 11
    }
    public construct(String text) {
        super(20)
        this.code = 21
    }
}
''',
            'Main': '''package probe
import model/Child
class Main {
    public static main(String[] args) {
        let item = Child(code: 4, id: 3)
        let pair = Child(5, 6)
        let first = Child(flag: true)
        let second = Child(text: "hi")
        let a = item.id
        let b = item.code
        let c = pair.id
        let d = pair.code
        let e = first.id
        let f = first.code
        let g = second.id
        let h = second.code
        external js { console.log(#{a}, #{b}, #{c}, #{d}, #{e}, #{f}, #{g}, #{h}); }
    }
}
''',
        }
        self.check(sources, expected='3 4 5 6 10 11 20 21\n')
        for args, column, token in [('code: 4, ix: 3', 41, 32), ('code: true, id: 3', 44, 32),
                                    ('1, false', 35, 28), ('1, 2, 3', 34, 30), ('flag: true, id: 3', 44, 32)]:
            with self.subTest(args=args):
                main = sources['Main'].replace('code: 4, id: 3', args)
                self.check(dict(sources, Main=main), dict(startLine=5, startColumn=20, endLine=5,
                                                          endColumn=column, startTokenIndex=22, endTokenIndex=token))

        # An explicit subset of storage names or a positional prefix already
        # occupies this entry. Check only the storage call, not the renamed flag.
        main = sources['Main'].split('        let pair')[0] + '    }\n}\n'
        for form in ('Bool id', 'Bool code', 'Int other', 'visible Bool flag'):
            with self.subTest(form=form):
                child = sources['Child'].replace('Bool flag', form)
                self.check(dict(sources, Child=child, Main=main), dict(startLine=5, startColumn=20, endLine=5,
                                                                       endColumn=41, startTokenIndex=22, endTokenIndex=32))

    def test_parent_storage_is_not_the_first_constructor(self):
        sources = {
            'Parent': '''package model
data class Parent {
    visible Int id
    public construct(Bool other) { this.id = 9 }
}
''',
            'Child': 'package model\ndata class Child extends Parent { visible Int code }',
            'Main': '''package probe
import model/Child
import model/Parent
class Main {
    public static main() {
        let item = Child(code: 4, id: 3)
        let pair = Child(5, 6)
        let direct = Parent(other: true)
        let a = item.id
        let b = item.code
        let c = pair.id
        let d = pair.code
        let e = direct.id
        external js { console.log(#{a}, #{b}, #{c}, #{d}, #{e}); }
    }
}
''',
        }
        self.check(sources, expected='3 4 5 6 9\n')

    def test_nonprimary_initialized_storage(self):
        sources = {
            'Parent': '''package probe
data class Parent {
    visible Int value = mark()
    public static mark() -> Int {
        external js { console.log('parent'); }
        return 41
    }
    public construct(Bool flag) {
        this.value = 17
        external js { console.log('explicit'); }
    }
}
''',
            'Child': '''package probe
data class Child extends Parent {
    visible Int code = childMark()
    public static childMark() -> Int {
        external js { console.log('child'); }
        return 42
    }
}
''',
            'Main': '''package probe
class Main {
    public static main() {
        let first = Child()
        let second = Child(value: 8)
        let third = Child(code: 9)
        let pair = Child(5, 6)
        let direct = Parent(flag: true)
        let a = first.value
        let b = first.code
        let c = second.value
        let d = second.code
        let e = third.value
        let f = third.code
        let g = pair.value
        let h = pair.code
        let i = direct.value
        external js { console.log(#{a}, #{b}, #{c}, #{d}, #{e}, #{f}, #{g}, #{h}, #{i}); }
    }
}
''',
        }
        self.check(sources, expected='parent\nchild\nchild\nparent\nparent\nexplicit\n41 42 8 42 41 9 5 6 17\n')

        for args, column, token in [('value: true', 40, 26), ('flag: true', 39, 26), ('1, 2, 3', 36, 28)]:
            with self.subTest(args=args):
                main = sources['Main'].replace('value: 8', args)
                self.check(dict(sources, Main=main), dict(startLine=5, startColumn=22, endLine=5,
                                                          endColumn=column, startTokenIndex=20, endTokenIndex=token))

        child = sources['Child'].replace('    public static childMark', '''    public construct(String text) {
        super(true)
        this.code = 23
        external js { console.log('child-explicit'); }
    }
    public static childMark''')
        main = sources['Main'].replace('        let a =', '''        let custom = Child(text: "tag")
        let j = custom.value
        let k = custom.code
        let a =''').replace('#{i});', '#{i}, #{j}, #{k});')
        self.check(dict(sources, Child=child, Main=main),
                   expected='parent\nchild\nchild\nparent\nparent\nexplicit\nparent\nexplicit\nchild\nchild-explicit\n'
                            '41 42 8 42 41 9 5 6 17 17 23\n')

    def test_mutable_storage_survives_explicit_overloads(self):
        sources = {
            'Parent': '''package model
data class Parent {
    visible var Int value = 41
    public construct(Bool flag) { this.value = 17 }
}
''',
            'Child': '''package model
data class Child extends Parent {
    visible Int code = 42
    public construct(String text) {
        super(true)
        this.code = 23
    }
}
''',
            'Main': '''package probe
import model/Parent
import model/Child
class Main {
    public static main(String[] args) {
        let first = Child()
        let second = Child(value: 0)
        let custom = Child(text: "tag")
        let direct = Parent(flag: true)
        let a = first.value
        first.value = 71
        let b = first.value
        let c = second.value
        let d = custom.value
        let e = custom.code
        let f = direct.value
        let g = Child().value
        external js { console.log(#{a}, #{b}, #{c}, #{d}, #{e}, #{f}, #{g}); }
    }
}
''',
        }
        self.check(sources, expected='41 71 0 17 23 17 41\n')
