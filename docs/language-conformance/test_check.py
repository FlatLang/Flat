import tempfile
import unittest
from pathlib import Path

from check import check


ROW = '''## Calls
- README: Calls
- Web: docs/example: call(x)
- Java: MethodCall.decodeStatement
- parse: FunctionCallParser: parses calls
- node: Es6FunctionExecution: runs calls
- Open: Does a call through a nullable receiver skip argument effects?
'''


class InventoryTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.write('README.md', '| Feature | Current coverage |\n| --- | --- |\n| Calls | partial |')
        self.web = self.write('packages/Flat-Website/src/routes/docs/example/+page.svelte', 'call(x)')
        self.java = self.write('packages/Flat-Java-Compiler/src/main/flat/tree/MethodCall.java',
                               '    public static MethodCall decodeStatement(Node parent) {')
        self.parser = self.write('packages/Flat-Parser/src/flat/parser/flat/FunctionCallParser_Test.flat',
                                 '    test `parses calls`() {')
        self.node = self.write('packages/Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6FunctionExecution_Test.flat',
                               '    async test `runs calls`() {\n        System.execute(["node", script])\n    }')

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def test_valid_and_explicit_gap(self):
        check(self.root, ROW)
        check(self.root, ROW.split('- parse')[0] + '- Gap: No Flat example located\n- Open: Can a callback recurse?')

    def test_parser_core_reference(self):
        row = ROW.replace('parse: FunctionCallParser', 'parser-core: ParseOperation')
        self.write('packages/Parser-Core/src/flat/parser/ParseOperation_Test.flat',
                   '    test `parses calls`() {')
        check(self.root, row)
        with self.assertRaises(ValueError):
            check(self.root, row.replace('parses calls', 'missing case'))

    def test_structure(self):
        for bad in ['', ROW + ROW, ROW.replace('parse:', 'passed:'), ROW.split('- Open')[0],
                    ROW.replace('parse:', 'type:'), ROW.replace('docs/example', '../example'),
                    ROW.replace('- Java:', '- Gap: missing\n- Java:'), ROW.replace('README: Calls', 'README: Other')]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(self.root, bad)

    def test_anchor_drift(self):
        for path, replacement in [(self.web, 'call(y)'), (self.java, '// decodeStatement('),
                                  (self.parser, '// test `parses calls`() {'),
                                  (self.node, '    test `runs calls`() {\n    }\n    test `other`() {\n        System.execute(["node", script])')]:
            original = path.read_text()
            path.write_text(replacement)
            with self.subTest(path=path), self.assertRaises(ValueError):
                check(self.root, ROW)
            path.write_text(original)
        self.parser.unlink()
        with self.assertRaises(ValueError):
            check(self.root, ROW)

    def test_node_helper_must_be_called_and_invoke_node(self):
        row = ROW.replace('Es6FunctionExecution:', 'Es6FunctionExecution via run:')
        self.assertRaises(ValueError, check, self.root, row)
        helper = '    async run() {\n        let response = System.execute(\n            ["node", script])\n    }'
        self.node.write_text('    async test `runs calls`() {\n        run()\n    }\n' + helper)
        check(self.root, row)
        self.assertRaises(ValueError, check, self.root, ROW)
        self.node.write_text(self.node.read_text().replace('"node"', '"echo"'))
        self.assertRaises(ValueError, check, self.root, row)

    def test_node_helper_returning_execution_response(self):
        row = ROW.replace('Es6FunctionExecution:', 'Es6FunctionExecution via run:')
        source = '''    async test `runs calls`() {
        let response = run(script)
    }
    async run(File script) -> ExecutionResponse {
        return System.execute(["node", script])
    }'''
        self.node.write_text(source)
        check(self.root, row)
        for old, new in [('= run(', '= other('), ('"node"', '"echo"'),
                         ('return System', '// return System')]:
            self.node.write_text(source.replace(old, new))
            with self.subTest(new=new), self.assertRaises(ValueError):
                check(self.root, row)

    def test_new_feature_requires_mapping(self):
        with (self.root / 'README.md').open('a') as doc:
            doc.write('\n| Defaults | pending |')
        with self.assertRaisesRegex(ValueError, 'Defaults'):
            check(self.root, ROW)


if __name__ == '__main__':
    unittest.main()
