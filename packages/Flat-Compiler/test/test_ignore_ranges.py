"""Exercise the parser's per-field marker locals through the Flat compiler."""
import unittest

import test_structured_returns

PARSER = test_structured_returns.PACKAGE.parent / 'Flat-Parser/src/flat/parser/flat/PrimitiveClassParser.flat'
MODEL = '''package probe
class SourceRange { public construct(visible Int start) {} }
'''
MAIN = '''package probe
class Main {
    public static main() {
        DECLARATION
        let absent = MARKER == null
        MARKER = SourceRange(17)
        let captured = MARKER
        MARKER = null
        if (captured != null) {
            let start = captured.start
            let cleared = MARKER == null
            external js { console.log(#{absent}, #{start}, #{cleared}); }
        }
    }
}
'''


class IgnoreRanges(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check

    def test_field_markers(self):
        lines = PARSER.read_text().splitlines()
        for name in ('dataIgnore', 'equalsIgnore', 'toStringIgnore'):
            declaration, = [line.strip() for line in lines if line.strip().startswith('var SourceRange')
                            and line.endswith(f' {name} = null')]
            with self.subTest(marker=name):
                self.check(MAIN.replace('DECLARATION', declaration).replace('MARKER', name),
                           dict(Model=MODEL), 'true 17 true\n')

    def test_required_and_unchecked(self):
        source = MAIN.replace('MARKER', 'dataIgnore')
        self.check(source.replace('DECLARATION', 'var SourceRange dataIgnore = null'), dict(Model=MODEL),
                   error=('binding.local-initializer-type', 4, 9, 42, 11, 16))
        unsafe = source.replace('DECLARATION', 'var SourceRange? dataIgnore = null').replace(
            'dataIgnore == null', 'dataIgnore.start', 1)
        self.check(unsafe, dict(Model=MODEL), error=('binding.unresolved-member', 5, 22, 38, 20, 23))

    def test_class_name_after_header_check(self):
        parser = PARSER.read_text()
        selection = parser.split('        require("class")\n', 1)[1].split('        let parameters =', 1)[0]
        selection = selection.replace('index < tokens.count', 'hasToken').replace(
            'identifier("Expected class name")', 'Name()')
        start = selection.index('(tokens[index].value')
        end = selection.index('"implements")', start) + len('"implements")')
        selection = selection[:start] + 'Main.header(isHeader)' + selection[end:]
        source = '''package probe
class Main {
    public static header(Bool value) -> Bool => value
    public static parse(Name? implicitName, Bool hasToken, Bool isHeader) -> Result {
''' + selection + '''        return Result(name)
    }
    public static main() {
        let supplied = Name()
        let a = Main.parse(supplied, true, true).name
        let b = Main.parse(null, true, true).name
        let c = Main.parse(supplied, true, false).name
        external js { console.log(#{a} === #{supplied}, #{b} != null, #{c} !== #{supplied}); }
    }
}
'''
        model = 'package probe\nclass Name {}\nclass Result { public construct(visible Name name) {} }\n'
        self.check(source, dict(Model=model), 'true true true\n')
