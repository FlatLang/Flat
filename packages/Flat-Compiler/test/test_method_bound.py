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
