"""Exercise a bounded method parameter through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Node {}
class Other {}
class Group {
    public inflateNode<NodeType extends Node>(NodeType node) -> NodeType {
        return node
    }
}
class Main {
    public static main() {
        let group = Group()
        let input = Node()
        let result = group.inflateNode(input)
        external js { console.log(#{input} === #{result}); }
    }
}
'''


class MethodBoundTest(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=60)

    def test_bound_preserves_argument_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), 'true\n')

    def test_invalid_bound_does_not_emit(self):
        for source, diagnostic in [
            (SOURCE.replace('extends Node', 'extends'), 'Expected function generic bound'),
            (SOURCE.replace('input = Node()', 'input = Other()'), 'inflateNode'),
        ]:
            with self.subTest(diagnostic=diagnostic), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(source, output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())


class MethodSlots(unittest.TestCase):
    def test_optional_bound(self):
        import test_structured_returns as t

        parser = Path(__file__).resolve().parents[2] / 'Flat-Parser/src/flat/parser/flat'
        text = (parser / 'PrimitiveFunctionParser.flat').read_text()
        start = text.index('                var PrimitiveTypeReferenceSyntax')
        block = text[start:text.index('                if (index >= tokens.count', start)]
        declaration = next(line.strip() for line in text.splitlines() if 'let bounds =' in line)
        model = '''package probe
class Token { public construct(visible String value) {} }
class PrimitiveTypeReferenceSyntax { public construct(visible Int range, visible String name) {} }
class PrimitiveClassParameterSyntax {
    public construct(String name, Int position, Int range, Bool runtimeReified = false,
        visible PrimitiveTypeReferenceSyntax? bound = null) {}
}
'''
        source = '''package probe
class Main {
    var Int index
    range(Int start, Int end) -> Int => start
    requireIdentifier(String message) -> String => "Base"
    public read(Token[] tokens) -> Bool {
        let parameterStart = 0
        let genericName = "T"
        ''' + declaration + '\n' + block + '''
        return bounds.first.bound != null
    }
    public static main() {
        let parser = Main()
        let first = parser.read([Token(",")])
        let second = parser.read([Token("extends")])
        external js { console.log(#{first}, #{second}); }
    }
}
'''
        t.StructuredReturns.check(self, source, dict(Model=model), 'false true\n')
