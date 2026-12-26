"""Compile the PackageSource map constructor and readers with the built Flat CLI."""
from pathlib import Path
import subprocess
import tempfile
import unittest

AIRSHIP = Path(__file__).resolve().parents[1]
CLI = AIRSHIP.parent / 'Flat-Compiler/dist/es6/index.js'
SOURCE = AIRSHIP / 'src/flat/airship/PackageSource.flat'

# Keep the real constructor delegation and reader bodies. Only the unrelated
# localDependencies property needs the dependency hierarchy.
def source():
    text = SOURCE.read_text()
    return ('package flat/airship\nimport flat/airship/services/DependencyService\n'
            'import flat/datastruct/HashMap\ndata class PackageSource {\n' +
            text[text.index('    public construct('):])


SUPPORT = {
    'Object': 'package flat\nclass Object {}',
    'String': '''package flat
class String extends Object {
    public construct(visible native String text) {}
    public equals(String other) -> Bool { external { return #{text} === #{other.text}; } return false }
}''',
    'Exception': '''package flat/airship
class Exception { public construct(String message) { external { throw Error(#{message.text}); } } }''',
    'DependencyService': '''package flat/airship/services
import flat/airship/Dependency
class DependencyService {
    public static getDependencyFromKeyValue(String key, String value) -> Dependency => Dependency()
}''',
    'Dependency': 'package flat/airship\nclass Dependency {}',
    'ExcludedSource': 'package flat/airship\nclass ExcludedSource { public construct(Object value) {} }',
    'DefaultExport': 'package flat/airship\nclass DefaultExport { public construct(Object value) {} }',
    'PackageBinary': 'package flat/airship\nclass PackageBinary { public construct(String key, String? value = null) {} }',
    'Pair': 'package flat/datastruct\nclass Pair<K,V> { public construct(visible K key, visible V value) {} }',
    'HashMap': '''package flat/datastruct
class HashMap<K,V> extends Object {
    public construct() {}
    this[String key] -> Object? { get { external { console.log(#{key.text}); } return null } }
    public containsKey(String key) -> Bool => false
    public map<Out>(func(Pair<K,V> x, Int i, HashMap<K,V> map) -> Out) -> Out[] => Array<Out>()
    public forEach(func(Pair<K,V> x, Int i, HashMap<K,V> map)) {}
}''',
    'Array': '''package flat/datastruct/list
class Array<E> extends Object {
    public construct() {}
    public add(E value) {}
    public addAll(E[] values) {}
    public map<Out>(func(E x, Int i, E[] array) -> Out) -> Out[] => Array<Out>()
}''',
    'Main': '''package probe
import flat/airship/PackageSource
import flat/airship/services/DependencyService
import flat/datastruct/HashMap
class Main {
    public static main() {
        let p = PackageSource(DependencyService(), "main", HashMap<String, Object>())
        external { console.log(#{p.name.text}); }
    }
}''',
}


class PackageSourceInputs(unittest.TestCase):
    def test_optional_lookups(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                files = []
                for name, body in dict(PackageSource=source(), **SUPPORT).items():
                    files.append(root / (name + '.flat'))
                    files[-1].write_text(body + '\n')
                if reverse:
                    files.reverse()
                out = root / 'out.js'
                result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main',
                                         '-o', out], cwd=root, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1300:])
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10).splitlines(),
                                 ['excluded', 'defaultExports', 'dependencies', 'bin',
                                  'mainClass', 'outDirectory', 'source', 'main'])


if __name__ == '__main__':
    unittest.main()
