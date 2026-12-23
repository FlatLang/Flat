"""Receiver-qualified properties and same-name methods have distinct call shapes."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TOOLS = '''package lib
extension class Tools {
    public Bool String.ready => this == "go"
    public ready(String this) -> Bool { return false; }
}
'''
MAIN = '''package app
import lib/Tools
class Main {
    public static read(String input) -> Bool { return input.ready; }
    public static main() {
        let result = read("go")
        let value = "go"
        let other = value.ready()
        external { console.log(#{result}, #{other}); }
    }
}
'''


class ExtensionProperty(unittest.TestCase):
    def check(self, client=MAIN, owner=TOOLS, error=None, span=None, matcher=None, owner_error=False, line=4, client_error=False):
        with tempfile.TemporaryDirectory() as tmp:
            main, tools = Path(tmp, 'Main.flat'), Path(tmp, 'Tools.flat')
            main.write_text(client)
            tools.write_text(owner)
            files = [main, tools]
            if matcher:
                files.append(Path(tmp, 'Matchers.flat'))
                files[-1].write_text(matcher)
            for i, order in enumerate((files, files[::-1])):
                out = Path(tmp, f'{i}.js')
                result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'app/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = result.stdout + result.stderr
                if error is None:
                    self.assertEqual(result.returncode, 0, log[-800:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true false\n')
                    continue
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out.exists())
                report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                self.assertTrue(report['complete'])
                record, = report['records']
                self.assertEqual(record['code'], error)
                self.assertEqual(Path(record['source']).resolve(), (tools if (matcher or owner_error) and not client_error else main).resolve())
                start, end, first, last = span
                self.assertEqual(record['range'], dict(startLine=line, endLine=line, startColumn=start,
                                                       endColumn=end, startTokenIndex=first, endTokenIndex=last))

    def test_regex_extension_after_instance_miss(self):
        owner = """package lib
extension class Tools {
    public split(Text this, Pattern regex) -> Bool { return true; }
    public split(Text this, Int n) -> Bool { return true; }
}
"""
        client = r"""package app
import lib/Text
import lib/Tools
import lib/Pattern
class Main { public static main() {
    let text = Text()
    let a = text.split(/\s+/);
    let b = text.split(1)
    external { console.log(#{a}, #{b}); }
} }
"""
        types = """package lib
class Pattern { public construct(visible String pattern) {} }
class Text { public split(Int n) -> Bool { return false; } }
"""
        self.check(client, owner, matcher=types)
        for source, declarations, line, token in (
            (client.replace(r'/\s+/', 'null'), owner, 7, 32),
            (client, owner.replace('public split(Text this, Pattern', 'private split(Text this, Pattern'), 7, 32),
            (client.replace('import lib/Tools\n', ''), owner, 6, 28),
        ):
            self.check(source, declarations, matcher=types, client_error=True, error='type.call-no-match',
                       line=line, span=(13, 17, token, token + 1))

    def test_property_and_call(self):
        self.check()

    def test_instance_callback_default(self):
        owner = '''package lib
class Items { public all(check(Int x) -> Bool, Bool stop = true) -> Bool { return stop && check(42); } }
'''
        client = '''package app
import lib/Items
class Main { public static main() {
    let items = Items()
    let a = items.all({ _ == 42 })
    let b = items.all({ _ == 42 }, false)
    external { console.log(#{a}, #{b}); }
} }
'''
        self.check(client, owner)
        for source, declaration, span in (
            (client, owner.replace(' = true', ''), (13, 35, 24, 34)),
            (client.replace('_ == 42', '_', 1), owner, (13, 29, 24, 32)),
            (client.replace('})', '}, true, true)', 1), owner, (13, 47, 24, 38)),
        ):
            self.check(source, declaration, error='type.call-no-match', span=span, line=5)

    def test_static_callback_default(self):
        owner = """package lib
class Scan {
    public static next(Int n, Int step = 1) -> Int { return n + step; }
    public static read(Int n, advance(Int, Int) -> Int = next) -> Int { return advance(n, 2); }
}
"""
        client = """package app
import lib/Scan
class Main { public static main() {
    let a = Scan.read(40)
    let b = Scan.read(40, (x, y) => x - y)
    external { console.log(#{a} === 42, #{b} !== 38); }
} }
"""
        self.check(client, owner)
        wrong = owner.replace('Int step = 1', 'Bool step = true').replace('n + step', 'n')
        for source, token in [(wrong, 40), (owner.replace('static next', 'next'), 41)]:
            self.check(client, source, error='type.call-no-match', owner_error=True,
                       line=4, span=(58, 62, token, token + 1))

    def test_sibling_inside_callback(self):
        owner = """package lib
extension class Tools {
    public matches(Int this, Items items, Int offset) -> Bool { return items.any({ matches(_, offset) }); }
    public matches(Int this, Int item, Int offset) -> Bool { return this + offset == item; }
}
"""
        client = """package app
import lib/Tools
import lib/Items
class Main { public static main() {
    let n = 40
    let a = n.matches(Items(), 2)
    let b = n.matches(Items(), 1)
    external { console.log(#{a}, #{b}); }
} }
"""
        items = """package lib
class Items { public any(check(Int x) -> Bool) -> Bool { return check(42); } }
"""
        self.check(client, owner, matcher=items)
        for invalid, end in [('null', 103), ('false', 104)]:
            self.check(client, owner.replace('matches(_, offset)', f'matches(_, {invalid})'), matcher=items,
                       error='type.call-no-match', line=3, span=(72, end, 22, 35))

    def test_explicit_local_sibling(self):
        owner = """package lib
extension class Tools {
    public enclosed(String this, Char first, Char last) -> Bool { return first == last; }
    public read(String this, Char first, Char last) -> Bool {
        var input = this
        while (input.enclosed(first, last)) { return true; }
        return false
    }
}
"""
        client = """package app
import lib/Tools
class Main { public static main() {
    let text = "hi"
    let a = text.read('x', 'x')
    let b = text.read('x', 'y')
    external { console.log(#{a}, #{b}); }
} }
"""
        self.check(client, owner)
        self.check(client, owner.replace('enclosed(first, last)', 'enclosed(first, null)'),
                   error='type.call-no-match', owner_error=True, line=6, span=(16, 21, 48, 49))
        self.check(client, owner.replace('public enclosed', 'private enclosed'),
                   error='semantic.primitive-expression', owner_error=True, line=6, span=(16, 43, 48, 56))

    def test_field_call_receiver(self):
        box = '''package lib
class Chars { public measure() -> Int { return 42; } }
class Box { public construct(visible Chars chars) {} }
'''
        owner = '''package lib
extension class Tools { public sizeOf(Box this) -> Int { return chars.measure(); } }
'''
        client = '''package app
import lib/Box
import lib/Chars
import lib/Tools
class Main { public static main() {
    let n = Box(Chars()).sizeOf()
    external { console.log(#{n} === 42, #{n} === 0); }
} }
'''
        self.check(client, owner, matcher=box)
        self.check(client, owner, matcher=box.replace('visible', 'private'), line=2,
                   error='binding.inaccessible-field', span=(65, 70, 16, 17))
        self.check(client, owner.replace('chars.measure', 'other.measure'), matcher=box, line=2,
                   error='binding.unresolved-member', span=(65, 70, 16, 17))

    def test_inherited_extension_receiver(self):
        types = '''package lib
class Base { public ready() -> Bool => true }
class Child extends Base {}
'''
        owner = '''package lib
extension class Tools {
    public check(Child this) -> Bool => ready()
    public explicitCheck(Child this) -> Bool => this.ready()
}
'''
        client = '''package app
import lib/Child
import lib/Tools
class Main { public static main() {
    let child = Child()
    let a = child.check()
    let b = child.explicitCheck()
    external { console.log(#{a}, !#{b}); }
} }
'''
        self.check(client, owner.replace('=> ready()', '=> this.ready()'), matcher=types)
        self.check(client, owner, matcher=types)
        self.check(client, owner.replace('=> ready()', '{ if (ready()) return true; return false; }'), matcher=types)
        local = owner.replace('check(Child this)', 'check(Child this, ready() -> Bool = { false })')
        self.check(client.replace('#{a}', '!#{a}'), local, matcher=types)
        sibling = '    public ready(Child this, Int n) -> Bool => false\n'
        self.check(client, owner.replace('    public explicitCheck', sibling + '    public explicitCheck'),
                   matcher=types, error='type.call-no-match', line=3, span=(41, 48, 15, 18))

    def test_applied_inherited_extension_receiver(self):
        for suffix in ('', '<T>'):
            types = f'''package lib
class Base<T> {{ public ready(T item) -> Bool => true }}
class Child{suffix} extends Base<{"T" if suffix else "Int"}> {{}}
'''
            child = 'Child<Int>' if suffix else 'Child'
            owner = f'''package lib
extension class Tools {{
    public check({child} this) -> Bool => ready(42)
    public explicitCheck({child} this) -> Bool => this.ready(42)
}}
'''
            client = f'''package app
import lib/Child
import lib/Tools
class Main {{ public static main() {{
    let child = {child}()
    let a = child.check()
    let b = child.explicitCheck()
    external {{ console.log(#{{a}}, !#{{b}}); }}
}} }}
'''
            with self.subTest(child=child):
                self.check(client, owner.replace('=> ready(', '=> this.ready('), matcher=types)
                self.check(client, owner, matcher=types)
                span = (46, 58, 18, 22) if suffix else (41, 53, 15, 19)
                self.check(client, owner.replace('=> ready(42)', '=> ready(false)'), matcher=types,
                           error='type.call-no-match', line=3, span=span)

    def test_implicit_receiver_method_in_condition(self):
        owner = """package lib
extension class Tools {
    public blank(Text this) -> Bool {
        if (trim().count == 0) return true
        return false
    }
}
"""
        client = """package app
import lib/Text
import lib/Tools
class Main { public static main() {
    let a = Text(0).blank()
    let b = Text(1).blank()
    external { console.log(#{a}, #{b}); }
} }
"""
        text = """package lib
class Text { public construct(visible Int count) {} public trim() -> Text { return this; } }
"""
        self.check(client, owner, matcher=text)
        for invalid, end in [('null', 23), ('false', 24)]:
            self.check(client, owner.replace('trim()', f'trim({invalid})'), matcher=text,
                       error='type.call-no-match', line=4, span=(13, end, 17, 21))

    def test_structured_condition(self):
        box = 'package lib\nclass Box { public construct(visible Int count) {} }\n'
        owner = ('package lib\nextension class Tools { public empty(Box this) -> Bool '
                 '{ if (count == 0) return true; return false; } }\n')
        client = '''package app
import lib/Box
import lib/Tools
class Main {
    public static main() {
        let empty = Box(0).empty()
        let full = Box(1).empty()
        external { console.log(#{empty}, #{full}); }
    }
}
'''
        self.check(client, owner, matcher=box)
        self.check(client, owner, matcher=box.replace('visible', 'private'), line=2,
                   error='binding.inaccessible-field', span=(62, 67, 17, 18))
        self.check(client, owner.replace('count', 'absent'), matcher=box, line=2,
                   error='binding.unresolved-member', span=(62, 68, 17, 18))

    def test_sibling_callback(self):
        owner = '''package lib
extension class Tools {
    public Bool String.ready => check((x) => x == 42)
    public check(String this, predicate(Int x) -> Bool) -> Bool { return predicate(42); }
    public ready(String this) -> Bool { return false; }
}
'''
        self.check(owner=owner)
        self.check(owner=owner.replace('x == 42', 'x'), owner_error=True, line=3,
                   error='type.callback-return', span=(46, 47, 18, 19))

    def test_sibling_this_is_an_argument_not_a_receiver_override(self):
        owner = '''package lib
extension class Tools {
    public Bool String.ready => check(this)
    public check(String this, String other) -> Bool { return this == other; }
    public ready(String this) -> Bool { return false; }
}
'''
        self.check(owner=owner)
        self.check(owner=owner.replace(', String other', '').replace('this == other', 'true'),
                   owner_error=True, line=3, error='type.call-no-match', span=(33, 44, 12, 16))

    def test_imported_implicit_condition(self):
        matcher = '''package lib
extension class Matchers { public matches(String this, Int n) -> Bool { return this == "go" && n == 1; } }
'''
        owner = '''package lib
import lib/Matchers
extension class Tools {
    public Bool String.ready => true
    public ready(String this) -> Bool { if (matches(1)) return false; return true; }
}
'''
        self.check(owner=owner, matcher=matcher)
        self.check(owner=owner.replace('matches(1)', 'matches(false)'), matcher=matcher, line=5,
                   error='type.call-no-match', span=(45, 59, 28, 32))

        # A lexical overload set wins even when only the import would match.
        sibling = owner.replace('    public Bool', '    public matches(String this, Bool flag) -> Bool { return flag; }\n    public Bool')
        self.check(owner=sibling, matcher=matcher, line=6,
                   error='type.call-no-match', span=(45, 55, 44, 48))

    def test_receiver_default(self):
        text = 'package lib\nclass Text { public construct(visible Int count) {} }\n'
        owner = '''package lib
extension class Tools {
    public last(Text this, Int start = count - 1) -> Int { return start; }
}
'''
        client = '''package app
import lib/Text
import lib/Tools
class Main { public static main() {
    let a = Text(7).last() == 6
    let b = Text(7).last(0) != 0
    external { console.log(#{a}, #{b}); }
} }
'''
        self.check(client, owner, matcher=text)
        self.check(client, owner.replace('count', 'missing'), matcher=text, line=3,
                   error='binding.unresolved-member', span=(40, 47, 15, 16))
        for invalid in ('null', 'false'):
            self.check(client.replace('last(0)', f'last({invalid})'), owner, matcher=text,
                       client_error=True, line=6, error='type.call-no-match', span=(13, 20, 35, 39))

    def test_sibling_defaults(self):
        owner = '''package lib
extension class Tools {
    public Bool String.ready => check()
    public check(String this, Int start = 0, Int step = 1) -> Bool { return this == "go" && step == 1; }
    public ready(String this) -> Bool { return check(step: 2); }
}
'''
        self.check(owner=owner)
        self.check(owner=owner.replace('check()', 'check(false)'), owner_error=True, line=3,
                   error='type.call-no-match', span=(33, 45, 12, 16))
        self.check(owner=owner.replace('step: 2', 'step: false'), owner_error=True, line=5,
                   error='type.call-no-match', span=(60, 65, 58, 59))

    def test_imported_implicit_call(self):
        matcher = '''package lib
extension class Matchers { public matches(String this, Int n) -> Bool { return this == "go" && n == 1; } }
'''
        owner = TOOLS.replace('extension class', 'import lib/Matchers\nextension class').replace('this == "go"', 'matches(1)')
        self.check(owner=owner, matcher=matcher)
        self.check(owner=owner.replace('matches(1)', 'matches(false)'), matcher=matcher,
                   error='type.call-no-match', span=(33, 47, 16, 20))

    def test_visibility_and_type(self):
        self.check(owner=TOOLS.replace('public Bool', 'private Bool'),
                   error='binding.unresolved-member', span=(55, 66, 20, 23))
        self.check(client=MAIN.replace('import lib/Tools', ''),
                   error='binding.unresolved-member', span=(55, 66, 16, 19))
        self.check(client=MAIN.replace('String input', 'Int input').replace('read("go")', 'read(5)'),
                   error='type.call-no-match', span=(52, 57, 20, 21))
