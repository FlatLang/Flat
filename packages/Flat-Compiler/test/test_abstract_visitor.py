"""Compile the actual unnamed VisitorBase against a minimal imported Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
BASE = PACKAGE.parent / 'Flat-AST-Visitor/src/flat/ast/visitor/VisitorBase.flat'
PROGRAM = '''package flat/ast/visitor
import flat/ast
class PrintVisitor extends VisitorBase {
    public construct() => super()
    override public visit(Node node) {
        let value = node.value
        external js { console.log(#{value}); }
    }
}
class Main {
    public static apply(VisitorBase visitor, Node node) { visitor.visit(node); }
    public static main() { apply(PrintVisitor(), Node(17)); }
}
'''


class AbstractVisitorTests(unittest.TestCase):
    def compile_visitor(self, program, error=None, base=BASE):
        with tempfile.TemporaryDirectory() as tmp:
            node = Path(tmp) / 'Node.flat'
            node.write_text('package flat/ast\nclass Node { public construct(public Int value) {} }\n')
            main = Path(tmp) / 'Main.flat'
            main.write_text(program)
            output = Path(tmp) / 'main.js'
            result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', base, node, main,
                                     '-target', 'es6', '-main', 'flat/ast/visitor/Main', '-o', output],
                                    cwd=tmp, capture_output=True, text=True, timeout=30)
            diagnostics = result.stdout + result.stderr
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, diagnostics)
                self.assertFalse(output.exists())
            else:
                self.assertEqual(result.returncode, 0, diagnostics)
                self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '17\n')

    def test_dispatch_through_abstract_visitor(self):
        self.compile_visitor(PROGRAM)

    def test_abstract_first_after_forwarder(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'VisitorBase.flat'
            source = BASE.read_text().replace('public abstract visit(Node node)',
                'public forward(Node node) => visit(node)\n    abstract public visit(Node node)')
            program = PROGRAM.replace('visitor.visit(node)', 'visitor.forward(node)')
            base.write_text(source)
            self.compile_visitor(program, base=base)
            self.compile_visitor(program.replace('visit(Node node) {', 'other(Node node) {'),
                                 "must implement abstract method 'visit'", base)
            base.write_text(source.replace('abstract public visit(Node node)',
                                           'abstract public visit(Node node) {}'))
            self.compile_visitor(program, 'Abstract method cannot have a body', base)

    def test_missing_override(self):
        self.compile_visitor(PROGRAM.replace('visit(Node node) {', 'other(Node node) {'),
                             "must implement abstract method 'visit'")

    def test_concrete_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'VisitorBase.flat'
            base.write_text(BASE.read_text().replace('abstract class', 'class'))
            self.compile_visitor(PROGRAM, "requires an abstract class", base)

    def test_incompatible_result(self):
        self.compile_visitor(PROGRAM.replace('visit(Node node) {', 'visit(Node node) -> Int {')
                             .replace('external js { console.log(#{value}); }', 'return value;'),
                             "Invalid override 'visit'")


if __name__ == '__main__':
    unittest.main()
