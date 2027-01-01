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
    def test_contextual_and_declared_callbacks(self):
        import test_structured_returns

        model = '''package probe
class Model { public static apply(callback(Int value) -> Int) -> Int { return callback(4) } }
'''
        source = '''package probe
class Main {
    public static main() {
        let value = Model.apply(CALLBACK)
        external js { console.log(#{value}); }
    }
}
'''
        for callback in ['n => n', '(Int n) => n']:
            with self.subTest(callback=callback):
                test_structured_returns.StructuredReturns.check(
                    self, source.replace('CALLBACK', callback), dict(Model=model), '4\n')
        for callback, reason in [('(n, m) => n', 'count'), ('(Bool n) => 1', 'type')]:
            with tempfile.TemporaryDirectory() as tmp:
                main, dependency = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                main.write_text(source.replace('CALLBACK', callback))
                dependency.write_text(model)
                for order in [(main, dependency), (dependency, main)]:
                    with self.subTest(callback=callback, first=order[0].name):
                        output = Path(tmp, 'out.js')
                        result = subprocess.run(['node', test_structured_returns.CLI, *order,
                                                 '-target', 'es6', '-main', 'probe/Main', '-o', output],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(output.exists())
                        self.assertIn(f'Lambda parameter {reason} does not match expected function',
                                      result.stdout + result.stderr)

    def test_factory_result_uses_applied_owner(self):
        import test_structured_returns

        deps = dict(Array=(PACKAGE / 'test-fixtures/nested-empty-array/Array.flat').read_text(),
                    Store="""package probe
class Store<K,V> {
 public ensure(K key, make() -> V) -> V => make()
}
""")
        source = """package probe
import flat/datastruct/list/Array
class Main {
 Store<String, Array<Object?>> items = Store()
 public save(String key, Object? data) {
  EXPR
 }
 public static main() {
  Main().save("a", null)
 }
}
"""
        lookup = 'items.ensure(key, { Array() })'
        for expr in ['let v = ' + lookup, 'let v = ' + lookup + '\n  v.add(data)',
                     lookup + '.add(data)', 'Array<Object?>().add(data)']:
            with self.subTest(expr=expr):
                test_structured_returns.StructuredReturns.check(self, source.replace('EXPR', expr), deps, '')
        wrong = 'items.ensure(key, { Array<Int>() }).add(data)'
        test_structured_returns.StructuredReturns.check(
            self, source.replace('EXPR', wrong), deps, error=('type.call-no-match', 6, 3, 38, 39, 54))

    def test_factory_result_respects_imported_owner(self):
        import test_structured_returns

        bucket = 'class Bucket<T> { public construct() {} }\n'
        deps = dict(Expected='package expected\n' + bucket, Other='package other\n' + bucket,
                    Store="""package probe
import expected/Bucket
class Store<K> {
 public ensure(make() -> Bucket<Object?>) -> Bucket<Object?> => make()
}
""")
        source = """package probe
import other/Bucket
class Main {
 public static main() {
  let v = Store<Int>().ensure({ Bucket() })
 }
}
"""
        check = test_structured_returns.StructuredReturns.check
        check(self, source.replace('other/Bucket', 'expected/Bucket'), deps, '')
        check(self, source, deps, error=('type.call-no-match', 5, 11, 44, 18, 33))

    def test_factory_callable_precedes_hidden_constructor(self):
        import test_structured_returns

        check = test_structured_returns.StructuredReturns.check
        deps = dict(Store='package probe\nclass Store<V> { public ensure(make() -> V) -> V => make() }\n',
                    Box='package probe\nclass Box<T> { public construct() {} }\n',
                    A='package a\nclass Make<T> { public construct() {} }\n')
        source = """package probe
IMPORTS
class Main {
 public static Make() -> Box<Int> { external js { console.log("static"); } return Box<Int>() }
 public static main() {
  let value = Store<Box<Int>>().ensure({ Make() })
 }
}
"""
        hidden = source.replace('IMPORTS', '')
        check(self, hidden, deps, 'static\n')
        local = hidden.replace('  let value', '  let Make = () => Box<Int>()\n  let value')
        check(self, local, deps, '')
        ambiguous = source.replace('IMPORTS', 'import a/Make\nimport b/Make')
        check(self, ambiguous, dict(deps, B=deps['A'].replace('package a', 'package b')),
              error=('binding.import-ambiguous', 2, 1, 14, 4, 9))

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
