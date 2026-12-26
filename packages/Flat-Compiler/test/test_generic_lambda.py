"""Run the generic lambda parameter fixture through the built public compiler."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class GenericLambdaTests(unittest.TestCase):
    def test_generic_parameter_preserves_argument_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'main.js'
            subprocess.run(['node', PACKAGE / 'dist/es6/index.js',
                            PACKAGE / 'test-fixtures/generic-lambda/Main.flat', '-target', 'es6',
                            '-main', 'probe/Main', '-o', output], cwd=tmp, check=True, timeout=30,
                           stdout=subprocess.PIPE)
            result = subprocess.run(['node', output], cwd=tmp, check=True, timeout=10,
                                    capture_output=True, text=True)
            self.assertEqual(result.stdout.strip(), 'same-pair')


class ParameterContract(unittest.TestCase):
    def test_parameter_type_slot(self):
        import test_structured_returns

        parser = PACKAGE.parent / 'Flat-Parser/src/flat/parser/flat'
        declaration = (parser / 'PrimitiveFunctionParameterSyntax.flat').read_text()
        slots = declaration.split('public construct(', 1)[1].split(') {', 1)[0]
        model = '''package probe
class SourceRange {}
class PrimitiveExpressionSyntax {}
class PrimitiveFunctionParameterSyntax {
    public construct(''' + slots + ''') {}
}
'''
        source = '''package probe
class Main {
    public static main() {
        let parameter = PrimitiveFunctionParameterSyntax(SourceRange(), TYPE, "item", omittedLambdaType: FLAG)
        let absent = parameter.typeName == null
        let omitted = parameter.omittedLambdaType
        external js { console.log(#{absent}, #{omitted}); }
    }
}
'''
        for spelling, flag in [('"Int"', 'false'), ('null', 'true')]:
            with self.subTest(spelling=spelling):
                test_structured_returns.StructuredReturns.check(
                    self, source.replace('TYPE', spelling).replace('FLAG', flag),
                    dict(Model=model), f'{flag} {flag}\n')


if __name__ == '__main__':
    unittest.main()
