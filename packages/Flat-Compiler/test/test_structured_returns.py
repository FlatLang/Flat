"""Branch returns retain declared storage and check the original source operand."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
CLI = PACKAGE / 'dist/es6/index.js'
ARRAY = '''package probe
import flat/datastruct/list/Array
class Main {
    public read(Bool active) -> Island[] {
        let header = Header()
        if (active) { return [header] }
        return [Island(), header]
    }
    public static main() {
        let owner = Main()
        let a = owner.read(true).count
        let b = owner.read(false).count
        external js { console.log(#{a}, #{b}); }
    }
}
'''
TEXT = '''package probe
import flat/String
class Main {
    public name(Bool present) -> String? => null {
        if (present) return "this"
        return null
    }
    public static main() {
        let owner = Main()
        let a = owner.name(true)
        let b = owner.name(false)
        external js { console.log(#{a} !== null, #{b} === null); }
    }
}
'''
STRING = '''package flat
class String { public construct(native String text) { external js { console.log(#{text}); } } }
'''


class StructuredReturns(unittest.TestCase):
    def check(self, source, dependencies, expected=None, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, text in dict(Main=source, **dependencies).items():
                path = Path(tmp, name + '.flat')
                path.write_text(text)
                files.append(path)
            for index, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{index}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main',
                                             '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-800:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    code, line, start, end, token, *stop = error
                    self.assertEqual(record['code'], code)
                    self.assertEqual(Path(record['source']).resolve(), files[0].resolve())
                    self.assertEqual(record['range'], dict(startLine=line, endLine=line, startColumn=start,
                                                          endColumn=end, startTokenIndex=token,
                                                          endTokenIndex=stop[0] if stop else token + 1))

    def test_import_alias_boundary(self):
        value = 'package other\nclass Value { public static answer() -> Int => 42 }\n'
        main = ('package probe\nimport other/Value\nclass Main { public static main() { '
                'let n = Value.answer(); external js { console.log(#{n}); } } }\n')
        deps = dict(Value=value)
        self.check(main, deps, '42\n')
        self.check(main.replace('import other', 'import static other').replace('Value.answer()', 'answer()'),
                   deps, '42\n')
        for path, code, column, stop in (
            ('other/Value as Alias', 'binding.import-alias-unsupported', 28, 13),
            ('static other/Value as Alias', 'binding.import-alias-unsupported', 35, 15),
            ('missing/Value', 'binding.import-unresolved', 21, 9),
            ('other/Value as 42', 'invalid-front-matter', 25, 13),
        ):
            self.check(main.replace('other/Value', path), deps, error=(code, 2, 1, column, 4, stop))
        self.check('package probe\nimport other/Value as\n', deps,
                   error=('invalid-front-matter', 2, 1, 22, 4, 11))

    def test_type_body_scanner_handoff(self):
        scanner = (PACKAGE.parent / 'Flat-Parser/src/flat/parser/flat/FlatTypeBodyMilestoneScanner.flat').read_text()
        fields = '\n'.join(line for line in scanner.splitlines() if line.startswith('    var Flat'))
        source = '''package probe
class Main {
FIELDS
    public run() -> Int {
        nonBraced = FlatNonBracedMemberMilestoneScanner(20)
        let pending = nonBraced
        if (!pending) return -1
        braced = FlatBracedMemberMilestoneScanner(pending.ordinal + 1)
        nonBraced = null
        let active = braced
        if (!active) return -2
        braced = null
        return active.ordinal
    }
    public static main() {
        let result = Main().run()
        external js { console.log(#{result}); }
    }
}
'''.replace('FIELDS', fields)
        deps = {name: 'package probe\nclass ' + name + ' { public construct(visible Int ordinal) {} }'
                for name in ('FlatNonBracedMemberMilestoneScanner', 'FlatBracedMemberMilestoneScanner')}
        self.check(source, deps, '21\n')

    def test_pending_header_reset(self):
        source = '''package probe
class Main {
    public static read(Int id) -> Int {
        var Header? header = Header(id)
        let paired = header
        if (!paired) return -1
        if (paired.id != 7) return -2
        header = null
        if (header) return -3
        return paired.id
    }
    public static main() {
        let hit = read(7)
        external js { console.log(#{hit}); }
    }
}
'''
        deps = dict(Header='package probe\ndata class Header { visible Int id }')
        self.check(source, deps, '7\n')
        self.check(source.replace('        if (!paired) return -1\n', ''), deps,
                   error=('binding.unresolved-member', 6, 13, 22, 30, 33))
        self.check(source.replace('return paired.id', 'return paired.missing'), deps,
                   error=('binding.unresolved-member', 10, 16, 30, 58, 61))

    def test_qualified_child_constructor(self):
        source = '''package probe
class Main {
    public static main() {
        let hit = LiteralParser.StringLiteralParser(17).pattern
        external js { console.log(#{hit}); }
    }
}
'''
        child = 'data class StringLiteralParser { visible Int pattern }'
        deps = dict(LiteralParser='package probe\nclass LiteralParser {}\n' + child)
        self.check(source, deps, '17\n')
        self.check(source.replace('17', ''), deps, '0\n')
        for bad in ('null', 'true'):
            self.check(source.replace('17', bad), deps, error=('type.call-no-match', 4, 19, 58, 14, 20))
        self.check(source.replace('17', '17, 2'), deps, error=('type.call-no-match', 4, 19, 59, 14, 22))
        self.check(source.replace('pattern', 'missing'), deps, error=('binding.unresolved-member', 4, 19, 64, 14, 22))
        shadow = source.replace('let hit', 'let LiteralParser = 1\n        let hit')
        self.check(shadow, deps, error=('type.call-no-match', 5, 19, 32, 18, 19))
        private = dict(LiteralParser='package probe\nclass LiteralParser { private ' + child + ' }')
        self.check(source, private, error=('binding.import-private', 4, 19, 56, 14, 20))

    def test_guarded_constructor_order(self):
        source = '''package probe
class Main {
    public static endLocation(Token token) => token.location.column + 1
    public static read(Token? token) -> Int {
        if (token && token.location) {
            let span = Span(token.location, endLocation(token))
            return span.end
        }
        return 0
    }
    public static main() {
        let hit = read(Token(Location(4)))
        let miss = read(null)
        external js { console.log(#{hit}, #{miss}); }
    }
}
'''
        deps = dict(Token='package probe\ndata class Token { visible Location location }',
                    Span='package probe\ndata class Span { visible Location start\n visible Int end }',
                    Location='package probe\ndata class Location { visible Int column }')
        self.check(source, deps, '5 0\n')
        member = 'binding.unresolved-member'
        self.check(source.replace('token && token.location', 'true'), deps, error=(member, 6, 29, 43, 41, 44))
        self.check(source.replace('endLocation(token)', 'token.missing'), deps, error=(member, 6, 45, 58, 49, 52))
        earlier_call = source.replace('token.location, endLocation(token)', 'getLocation(token), token.location.column')
        earlier_call = earlier_call.replace('    public static read',
                                            '    public static getLocation(Token t) => t.location\n    public static read')
        self.check(earlier_call, deps, error=(member, 7, 49, 63, 61, 64))
        self.check(source.replace('endLocation(token)', 'null'), deps, error=('type.call-no-match', 6, 24, 50, 43, 51))

    def test_guarded_name_after_while(self):
        source = '''package probe
class Main {
    public static publish(String? input, Int count) -> Int {
        let name = input
        if (name == null) return 0
        var Int i = 0
        while (i < count) { i++; }
        let header = Header(name)
        let stored = header.name
        external js { console.log(#{stored}); }
        return i
    }
    public static main() {
        let hit = publish("select", 3)
        let miss = publish(null, 2)
        external js { console.log(#{hit}, #{miss}); }
    }
}
'''
        deps = dict(Header='package probe\ndata class Header { visible String name }')
        self.check(source, deps, 'select\n3 0\n')
        branch = source.replace('while (i < count)', 'if (count > 0)')
        self.check(branch, deps, 'select\n1 0\n')
        changed = branch.replace('let name', 'var String? name').replace('i++;', 'name = null; i++;')
        self.check(changed, deps, error=('type.call-no-match', 8, 22, 34, 56, 60))
        mutable = source.replace('let name', 'var String? name').replace('i++;', 'name = null; i++;')
        self.check(mutable, deps, error=('type.call-no-match', 8, 22, 34, 56, 60))
        for bad in ('input', 'null'):
            self.check(source.replace('Header(name)', f'Header({bad})'), deps,
                       error=('type.call-no-match', 8, 22, 30 + len(bad), 50, 54))
        self.check(source.replace('let name', 'var String name'), deps,
                   error=('binding.local-initializer-type', 4, 9, 32, 19, 24))

    def test_guarded_foreach(self):
        source = '''package probe
class Main {
    public static count(Group? input) -> Int {
        let group = input
        if (group == null) return 0
        var Int n = 0
        for (span in group.spans) { n += span; }
        return n + group.spans.count
    }
    public static main() {
        let hit = count(Group([3, 5]))
        let miss = count(null)
        external js { console.log(#{hit}, #{miss}); }
    }
}
'''
        deps = dict(Group='package probe\ndata class Group { visible Int[] spans }')
        self.check(source, deps, '10 0\n')
        for bad in ('input.spans', 'group.missing'):
            self.check(source.replace('group.spans', bad), deps,
                       error=('binding.unresolved-member', 7, 22, 22 + len(bad), 37, 40))

    def test_continue_guard(self):
        source = '''package probe
class Main {
    public static count(Group? input) -> Int {
        var Int n = 0
        for (span in [1, 2]) {
            let group = input
            if (group == null) continue
            if (group.spans.count != span) continue
            n += group.spans.count
        }
        return n
    }
    public static main() {
        let hit = count(Group([3, 5]))
        let miss = count(null)
        external js { console.log(#{hit}, #{miss}); }
    }
}
'''
        deps = dict(Group='package probe\ndata class Group { visible Int[] spans }')
        self.check(source, deps, '2 0\n')
        for bad in ('input.spans', 'group.missing'):
            self.check(source.replace('group.spans', bad), deps,
                       error=('binding.unresolved-member', 8, 17, 17 + len(bad), 45, 48))

    def test_declared_branch_cast(self):
        source = '''package probe
class Main {
    public static narrow(Match value) -> Group {
        if (value) return (Group)value
        return Group()
    }
    public static main() {
        let group = Group()
        let result = narrow(group)
        external js { console.log(#{result} === #{group}); }
    }
}
'''
        deps = dict(Match='package probe\nclass Match {}', Group='package probe\nclass Group extends Match {}')
        self.check(source, deps, 'true\n')
        self.check(source.replace('(Group)value', '(Group)missing'), deps,
                   error=('binding.unresolved-reference', 4, 34, 41, 23))

    def test_parser_node_array(self):
        ast = PACKAGE.parent / 'Flat-AST/src/flat/ast'
        deps = {name: (ast / (name + '.flat')).read_text()
                for name in ('Node', 'Expression', 'FunctionCallNode', 'LambdaNode', 'LocalScopeNode')}
        deps['Array'] = (PACKAGE / 'test-fixtures/field-array-literal/Array.flat').read_text()
        deps['Other'] = 'package probe\nimport flat/ast/Expression\nclass Other implements Expression {}'
        source = '''package probe
import flat/ast
import flat/datastruct/list/Array
class Main {
    public take(Node[] nodes) -> Int => nodes.count
    public static main() {
        let item = LambdaNode()
        let result = Main().take([FunctionCallNode(), item, LocalScopeNode()])
        external js { console.log(#{result}); }
    }
}
'''
        self.check(source, deps, '3\n')
        self.check(source.replace('item, LocalScopeNode()', 'Other()'), deps,
                   error=('type.array-element-conversion', 8, 55, 62, 57, 60))
        self.check(source.replace('let item =', 'var LambdaNode? item ='), deps,
                   error=('type.array-element-conversion', 8, 55, 59, 59, 60))
        existing = source.replace('let item = LambdaNode()', 'LambdaNode[] item = [LambdaNode()]')
        self.check(existing.replace('[FunctionCallNode(), item, LocalScopeNode()]', 'item'), deps,
                   error=('type.call-no-match', 8, 22, 28, 50, 53))

    def test_declared_array(self):
        deps = dict(Array=(PACKAGE / 'test-fixtures/field-array-literal/Array.flat').read_text(),
                    Island='package probe\nclass Island {}', Header='package probe\nclass Header extends Island {}')
        self.check(ARRAY, deps, '1 2\n')
        for bad in ('true', '1', 'null'):
            self.check(ARRAY.replace('[header]', f'[{bad}]'), deps,
                       error=('type.array-element-conversion', 6, 31, 31 + len(bad), 37))

    def test_nullable_text(self):
        deps = dict(String=STRING)
        self.check(TEXT, deps, 'this\ntrue true\n')
        for bad in ('true', '1'):
            self.check(TEXT.replace('"this"', bad), deps, error=('type.return', 5, 29, 29 + len(bad), 26))
        native = TEXT.replace('"this"', 'raw').replace('if (present)', 'native String raw = "wrong"\n        if (present)')
        self.check(native, deps, error=('type.return', 6, 29, 32, 31))

    def test_first_return(self):
        from test_array_signatures import BINDER
        from test_guard_write import GuardWrite

        source = BINDER.read_text()
        start = source.index('    firstReturnType(')
        method = source[start:source.index('\n    }', start) + 6]
        model = '''package probe
class SemanticType { public construct(visible Int id) {} }
class BoundExpression { public construct(visible SemanticType semanticType) {} }
class BoundStatement {}
class BoundReturnStatement extends BoundStatement { public construct(visible BoundExpression? value) {} }
class BoundIfStatement extends BoundStatement {
    public construct(visible BoundStatement[] yes, visible BoundStatement[] no) {}
    public thenValues() -> BoundStatement[] => yes
    public elseValues() -> BoundStatement[] => no
}
class Case { public construct(visible BoundStatement[] items) {} public statementValues() -> BoundStatement[] => items }
class BoundSwitchStatement extends BoundStatement {
    public construct(visible Case[] cases) {}
    public caseValues() -> Case[] => cases
}
class BoundForEachStatement extends BoundStatement {
    public construct(visible BoundStatement[] items) {}
    public body() -> BoundStatement[] => items
}
class BoundWhileStatement extends BoundStatement {
    public construct(visible BoundStatement[] items) {}
    public bodyValues() -> BoundStatement[] => items
}
'''
        main = '''package probe
class Main {
METHOD
    public show(BoundStatement[] items) {
        let result = firstReturnType(items)
        if (result) {
            let id = result.id
            external js { console.log(#{id}); }
        } else { external js { console.log("none"); } }
    }
    public static main() {
        let owner = Main()
        let empty = BoundReturnStatement(null)
        let a = BoundReturnStatement(BoundExpression(SemanticType(1)))
        let b = BoundReturnStatement(BoundExpression(SemanticType(2)))
        owner.show(BoundStatement[])
        owner.show([empty])
        owner.show([empty, a, b])
        owner.show([BoundIfStatement([a], [b]), b])
        owner.show([BoundIfStatement([empty], [b]), a])
        owner.show([BoundSwitchStatement([Case([empty]), Case([b]), Case([a])]), a])
        owner.show([BoundForEachStatement([BoundWhileStatement([empty, a])]), b])
    }
}
'''.replace('METHOD', method)
        GuardWrite.check(self, main, support=model, expected='none\nnone\n1\n1\n2\n2\n1\n')
        for expression in ('if (returned.value) return returned.value.semanticType',
                           'return returned.value.semanticType'):
            with self.subTest(expression=expression):
                invalid = '''package probe
class Main {
    read(BoundReturnStatement returned) -> SemanticType => null {
        EXPR
    }
    public static main() {}
}
'''.replace('EXPR', expression)
                column = 9 + expression.index('returned.value.semanticType', expression.index('return '))
                GuardWrite.check(self, invalid, ('binding.unresolved-member', "Unknown member 'semanticType'",
                                                (4, column, 4, column + 27)), support=model)

    def test_retype_returns(self):
        from test_array_signatures import BINDER
        from test_guard_write import GuardWrite

        # Replay the real guard, loop exit and required argument without the IR registry.
        branch = BINDER.read_text().split('\n    retypeReturns(', 1)[1].split(
            'let returned = (BoundReturnStatement)statement', 1)[1].split(
            'var TypeConversion conversion', 1)[0]
        model = '''package probe
class BoundExpression { public construct(visible Int id) {} }
class BoundReturnStatement {
    public construct(visible Int range, visible Int requiredType, visible BoundExpression? value = null) {}
}
class Result {
    public add(BoundReturnStatement item) {
        let range = item.range
        let required = item.requiredType
        external js { console.log("bare", #{range}, #{required}); }
    }
}
'''
        main = '''package probe
class Main {
    adaptText(BoundExpression value, Int required) -> BoundExpression {
        let id = value.id
        external js { console.log("adapt", #{id}, #{required}); }
        return value
    }
    public run(BoundReturnStatement[] items, Int returnType) {
        let result = Result()
        for (returned in items) {
            BRANCH
            let id = returnedValue.id
            external js { console.log("value", #{id}); }
        }
    }
    public static main() {
        Main().run([BoundReturnStatement(1, 0), BoundReturnStatement(2, 0, BoundExpression(7))], 9)
    }
}
'''.replace('BRANCH', branch.strip())
        GuardWrite.check(self, main, support=model, expected='bare 1 9\nadapt 7 9\nvalue 7\n')

    def test_external_return(self):
        from test_array_signatures import BINDER
        from test_guard_write import GuardWrite

        # Replay the production loop with a required statement array at the recursive boundary.
        source = BINDER.read_text().split('\n    retypeReturns(', 1)[1]
        start = source.index('for (piece in block.segmentValues())')
        loop = source[start:source.index('\n            } else if', start)]
        model = '''package probe
class BoundStatement {}
class BoundReturnStatement extends BoundStatement { public construct(visible Int id) {} }
class BoundExternalCodeSegment {
    public construct(visible Int range, String text, visible BoundStatement? statement = null) {}
}
class Block {
    public construct(visible BoundExternalCodeSegment[] items) {}
    visible Int range = 17
    visible Int target = 23
    public nameBindingValues() -> Int => 31
    public segmentValues() -> BoundExternalCodeSegment[] => items
}
class BoundExternalStatement {
    public construct(visible Int range, visible Int target, Pieces pieces, visible Int names) {}
}
class Result {
    public add(BoundExternalStatement block) {
        external js { console.log(#{block.range}, #{block.target}, #{block.names}); }
    }
}
class Typed { public construct(visible BoundStatement first) {} }
class Pieces {
    public add(BoundExternalCodeSegment piece) {
        let range = piece.range
        let item = piece.statement
        external js { globalThis.output.push(#{piece}); }
        if (item && item.class.isOfType(BoundReturnStatement.class)) {
            let returned = (BoundReturnStatement)item
            let id = returned.id
            external js { console.log(#{range}, #{id}); }
        }
    }
}
'''
        main = '''package probe
class Main {
    retypeReturns(BoundStatement[] statements, Int required) -> Typed {
        for (item in statements) {
            let returned = (BoundReturnStatement)item
            return Typed(BoundReturnStatement(returned.id + required))
        }
        return Typed(BoundStatement())
    }
    public rewrite(Block block, Int returnType) {
        let result = Result()
        let pieces = Pieces()
        LOOP
    }
    public static main() {
        let literal = BoundExternalCodeSegment(1, "text")
        let other = BoundExternalCodeSegment(2, "", BoundStatement())
        let original = BoundReturnStatement(3)
        let segment = BoundExternalCodeSegment(4, "", original)
        external js { globalThis.output = []; }
        Main().rewrite(Block([literal, segment, other]), 10)
        external js {
            const pieces = globalThis.output;
            console.log(pieces.length, pieces[0] === #{literal}, pieces[2] === #{other},
                pieces[1] !== #{segment}, #{original.id});
        }
    }
}
'''.replace('LOOP', loop)
        GuardWrite.check(self, main, support=model, expected='4 13\n17 23 31\n3 true true true 3\n')

    def test_validate_returns(self):
        from test_array_signatures import BINDER
        from test_guard_write import GuardWrite

        # Compile the two production guards independently so a failure in the first
        # cannot mask the nullable element at the recursive call.
        source = BINDER.read_text().split('\n    validateReturns(', 1)[1]
        direct = source.split('let returned = (BoundReturnStatement)statement', 1)[1].split(
            '} else if (statement.class.isOfType(BoundExternalStatement.class))', 1)[0]
        embedded = source.split('for (piece in ((BoundExternalStatement)statement).segmentValues()) {', 1)[1].split(
            '\n                }\n            } else if', 1)[0]
        model = '''package probe
class BoundStatement {}
class BoundExpression { public construct(visible Int id) {} }
class BoundReturnStatement extends BoundStatement { public construct(visible BoundExpression? value) {} }
class Piece { public construct(visible BoundStatement? statement) {} }
'''
        # Keep the guard and required adapter input; the package tests own the
        # conversion table and the diagnostic for a non-unit bare return.
        guard, call = direct.split('var TypeConversion conversion', 1)
        guard = guard[:guard.index('if (returnType.value()')] + 'continue\n                }'
        adapter = call.split('adaptText(', 1)[1].split(').semanticType', 1)[0]
        reject = call.split('rejectReturn(', 1)[1].split(')', 1)[0]
        main = '''package probe
class Main {
    adaptText(BoundExpression value, Int required) -> BoundExpression {
        let id = value.id
        external js { console.log("adapt", #{id}); }
        return BoundExpression(required)
    }
    rejectReturn(Int methodName, BoundExpression value, Int required) {
        let id = value.id
        external js { console.log("reject", #{methodName}, #{id}, #{required}); }
    }
    public run(BoundReturnStatement[] items, Int methodName, Int returnType) {
        for (returned in items) {
            GUARD
            let adapted = adaptText(ADAPTER)
            if (adapted.id == returnType) rejectReturn(REJECT)
        }
    }
    public static main() {
        Main().run([BoundReturnStatement(null), BoundReturnStatement(BoundExpression(7))], 1, 2)
    }
}
'''.replace('GUARD', guard).replace('ADAPTER', adapter).replace('REJECT', reject)
        with self.subTest(site='value'):
            GuardWrite.check(self, main, support=model, expected='adapt 7\nreject 1 7 2\n')
        external = '''package probe
class Main {
    validateReturns(BoundStatement[] items, Int methodName, Int returnType, Bool deferredUnknown) {
        for (item in items) {
            let returned = (BoundReturnStatement)item
            let value = returned.value
            if (value) {
                let id = value.id
                external js { console.log(#{id}, #{methodName}, #{returnType}, #{deferredUnknown}); }
            }
        }
    }
    public run(Piece[] pieces, Int methodName, Int returnType, Bool deferredUnknown) {
        for (piece in pieces) {
            EMBEDDED
        }
    }
    public static main() {
        let a = Piece(BoundReturnStatement(BoundExpression(7)))
        let b = Piece(BoundReturnStatement(BoundExpression(4)))
        Main().run([Piece(null), a, Piece(BoundStatement()), b], 1, 2, true)
    }
}
'''.replace('EMBEDDED', embedded)
        with self.subTest(site='statement'):
            GuardWrite.check(self, external, support=model, expected='7 1 2 true\n4 1 2 true\n')
