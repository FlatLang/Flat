"""Direct partial return-if chains through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Main {
    static mark(Int value) -> Int {
        external js { globalThis.trace += #{value}; }
        return value
    }
    static select(Int kind) -> Int {
        return if (mark(1) == kind) {
            mark(4)
        } else if (mark(2) == kind) {
            mark(5)
        } else if (mark(3) == kind) {
            throw "stop"
        }
        return mark(6)
    }
    public static main() {
        external js { globalThis.trace = ''; }
        mark(select(1))
        mark(select(2))
        mark(select(0))
        try { mark(select(3)) } catch (String error) { mark(7) }
        external js { console.log(globalThis.trace); }
    }
}
'''


class PartialReturnTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=120)

    def test_first_match_throw_and_fallthrough(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10),
                             '1441255123661237\n')

    def test_invalid_arms_and_value_context_do_not_emit(self):
        for before, after, diagnostic in [
            ('return if', 'let result = if', "Expected 'else' in if expression"),
            ('mark(5)', 'missing(5)', 'missing'),
            ('mark(4)', 'false', 'cannot return'),
            ('throw "stop"', 'throw', 'Throw arm requires a value'),
        ]:
            with self.subTest(after=after), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(SOURCE.replace(before, after), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())


class PartialContract(unittest.TestCase):
    def test_partial_return_sentinel(self):
        import test_structured_returns

        parser = Path(__file__).resolve().parents[2] / 'Flat-Parser/src/flat/parser/flat/PrimitiveExpressionParser.flat'
        text = parser.read_text()
        start = text.index('    public partialReturn(')
        method = text[start:text.index('\n    }', start) + 6]
        source = '''package probe
class Main {
    var Int index
    var Bool statementArms
    var Tokens tokens
    initialize(Int values, Int snapshot, Int offset, Int? enclosing) { tokens = Tokens(values) }
    returnBranch(Int start) -> PrimitiveIfSyntax {
        statementArms = tokens.count == 1
        return PrimitiveIfSyntax()
    }
''' + method.replace('Token[] values, SourceSnapshotIdentity sourceSnapshot', 'Int values, Int sourceSnapshot') + '''
    public static main() {
        let parser = Main()
        let found = parser.partialReturn(1, 0, 0)
        let fallback = parser.partialReturn(2, 0, 0)
        external js { console.log(#{found} != null, #{fallback} === null); }
    }
}
'''
        model = '''package probe
class PrimitiveIfSyntax {}
class Tokens { public construct(visible Int count) {} }
'''
        test_structured_returns.StructuredReturns.check(self, source, dict(Model=model), 'true true\n')


if __name__ == '__main__':
    unittest.main()
