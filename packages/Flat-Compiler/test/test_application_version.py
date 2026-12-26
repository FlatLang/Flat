"""Generated CLI regression: a qualified field is not proof of Core provenance."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGES = Path(__file__).resolve().parents[2]
CLI = PACKAGES / 'Flat-Compiler/dist/es6/index.js'
APP = PACKAGES / 'Flat-Core/src/flat/App.flat'
VERSION = json.loads((PACKAGES / 'Airship/flat.json').read_text())['version']
MAIN = '''package probe
import flat/App
class Main {
    public static main() {
        let value = "v#{App.version}"
        external { console.log(#{value}); }
    }
}
'''


class ApplicationVersion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.main = self.root / 'Main.flat'
        self.main.write_text(MAIN)
        self.shadow = self.root / 'packages/Flat-Core/src/flat/App.flat'
        self.shadow.parent.mkdir(parents=True)
        self.shadow.write_bytes(APP.read_bytes())

    def compile(self, inputs, out, *options):
        return subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main',
                               '-o', out, *options], cwd=self.root, text=True,
                              capture_output=True, timeout=60)

    def execute(self, inputs, out, expected, *options, reused=False):
        result = self.compile(inputs, out, *options)
        self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-900:])
        self.assertEqual('Unchanged ' in result.stdout, reused, result.stdout[-500:])
        self.assertEqual(subprocess.check_output(['node', out], cwd=self.root, text=True,
                                                 timeout=10), expected + '\n')
        return json.loads(Path(str(out) + '.flat-incremental.json').read_text())['key']

    def test_unconfigured_and_unrelated_properties(self):
        for app in (APP, self.shadow):
            for inputs in ((app, self.main), (self.main, app)):
                with self.subTest(app=app, first=inputs[0]):
                    self.execute(inputs, self.root / 'default.js', 'vnull')
                    for props in ('name=other', f'version={VERSION},author=other'):
                        out = self.root / 'invalid.js'
                        result = self.compile(inputs, out, '-app-props', props)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn('unsupported', (result.stdout + result.stderr).lower())
                        self.assertFalse(out.exists())

    def test_explicit_dependency_ownership(self):
        # Isolate the real declaration from the rest of the Core library. The
        # caller, not its bytes or checkout layout, designates this dependency.
        root = self.root / 'selected'
        app = root / 'flat/App.flat'
        app.parent.mkdir(parents=True)
        app.write_bytes(APP.read_bytes())
        for inputs in ((self.main, '-l', root), ('-l', root, self.main)):
            with self.subTest(first=inputs[0]):
                out = self.root / 'program.js'
                keys = []
                for version in (VERSION, VERSION, 'next"\\${1+2}#{x},a=b\n\t'):
                    keys.append(self.execute(inputs, out, 'v' + version,
                                             '-core-source', root, '-app-version', version,
                                             reused=len(keys) == 1))
                self.assertEqual(keys[0], keys[1])
                self.assertNotEqual(keys[1], keys[2])
                self.assertNotIn(self.execute(inputs, out, 'vnull'), keys)

    def test_owner_change_and_competing_declaration(self):
        root = self.shadow.parents[1]
        other = self.root / 'alternate'
        alternate = other / 'flat/App.flat'
        alternate.parent.mkdir(parents=True)
        alternate.write_bytes(APP.read_bytes())
        out = self.root / 'program.js'
        keys = [self.execute((self.main, '-l', owner), out, 'v' + VERSION,
                             '-core-source', owner, '-app-version', VERSION)
                for owner in (root, other)]
        self.assertNotEqual(*keys)
        before = out.read_bytes()
        for extra in ((self.shadow,), ('-l', other), (root,)):
            result = self.compile((self.main, '-l', root, *extra), out,
                                  '-core-source', root, '-app-version', VERSION)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(out.read_bytes(), before)

    def test_implicit_object_parent(self):
        root = self.shadow.parents[1]
        (root / 'flat/Object.flat').write_text('package flat\nclass Object {}')
        for inputs in ((self.main, '-l', root), ('-l', root, self.main)):
            with self.subTest(first=inputs[0]):
                self.execute(inputs, self.root / 'inherited.js', 'v' + VERSION,
                             '-core-source', root, '-app-version', VERSION)

    def test_field_contract(self):
        root = self.shadow.parents[1]
        for index, field in enumerate(('private static String version = null',
                                       'visible String version = null',
                                       'visible static String version = "other"',
                                       'visible static Object version = null',
                                       'public static String version => "getter"')):
            with self.subTest(field=field):
                self.shadow.write_text('package flat\nclass App { ' + field + ' }')
                out = self.root / f'contract{index}.js'
                result = self.compile((self.main, '-l', root), out,
                                      '-core-source', root, '-app-version', VERSION)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out.exists())

    def test_symlink_root_and_alias_before_deduplication(self):
        root = self.shadow.parents[1]
        alias = self.root / 'alias'
        alias.symlink_to(root, target_is_directory=True)
        for index, (owner, roots) in enumerate(((alias, ('-l', alias)),
                                                (root, ('-l', root, '-l', alias)),
                                                (root, (alias, '-l', root)))):
            with self.subTest(roots=roots):
                out = self.root / f'alias{index}.js'
                result = self.compile((self.main, *roots), out, '-core-source', owner, '-app-version', VERSION)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out.exists())

    def test_invalid_ownership(self):
        root = self.shadow.parents[1]
        owner = ('-core-source', root, '-app-version', VERSION)
        cases = [(self.shadow,), ('-l', root, self.shadow), ('-l', root, '-l', root),
                 ('-l', root, '-x', self.shadow), ('-l', root, '-app-version', 'other'),
                 ('-l', root, '-core-source', root), ('-l', root, '-app-props', 'name=other')]
        for index, args in enumerate(cases):
            with self.subTest(args=args):
                out = self.root / f'invalid{index}.js'
                result = self.compile((self.main, *args), out, *owner)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out.exists())
        self.shadow.unlink()
        self.shadow.symlink_to(APP)
        result = self.compile((self.main, '-l', root), out, *owner)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(out.exists())


class VersionSourceCompilation(unittest.TestCase):
    """Compile the production guards with small typed collaborators, not Java flow rules."""

    def test_metadata_guards(self):
        def section(path, start, end):
            text = (PACKAGES / path).read_text()
            first = text.index(start)
            return text[first:text.index(end, first)]

        loading = section('Flat-Project-Loading/src/flat/project/AirshipCompilerArguments.flat',
                          '        var CoreApplicationVersion? coreVersion', '        let options = CompilerOptions')
        discovery = 'Flat-Compiler/src/flat/compiler/CompilerSourceDiscovery.flat'
        owner = section(discovery, '        admittedApp = false', '        for (root in package.sourceRoots)')
        selection = section(discovery, '            selectingCore =', '            select(dependency.sourceLocation')
        route = section(discovery, '            // IO uses lstat', '            walk(root, exclusions')
        args = section('Airship/src/flat/airship/services/InstallService.flat',
                       '    public async getFlatcInstallArguments(', '        args.addAll(forwarded)').rsplit(
                           '        if (excludeSource) {', 1)[1].split('}', 1)[1]
        binding = section('Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveClassBinder.flat',
                          '            let fieldSource = field.initializer',
                          '                if (fieldType.kind() != "string"').split('\n', 1)[1]
        support = '''package flat
class SymbolIdentity { visible String value = "id" }
class PrimitiveApplicationVersion { public literal() -> String => "test" }
class SemanticTypes { public static stringType() -> Int => 1 }
class BoundLiteralExpression { public construct(Int range, Int type, String value) {} }
class CoreApplicationVersion {
    public construct(visible String sourceRoot, visible String version) {}
    public requireOwner(Int dependencies) {}
}
class Exception { public construct(String message) {} }
class File {
    public construct(visible String normalizedLocation) {}
    public construct(File parent, String child) { this.normalizedLocation = child }
    visible Bool isDirectory = true
    visible Bool isFile = true
    public getCanonicalFileSync() -> File => this
}
class Package {
    visible Int dependencies = 1
    visible String version = "one"
}
class Airship { visible Package package = Package() }
class Dependency { visible String sourceLocation = "ok" }
class Args { public effect() {} public addAll(String[] values) {} }
'''
        source = '''package flat
class Main {
    var String? designatedApp = null
    var Bool selectingCore
    var Bool admittedApp
    public construct(private Airship airship, private CoreApplicationVersion? coreVersion = null,
        private SymbolIdentity? versionField = null, private PrimitiveApplicationVersion? applicationVersion = null) {}
    public bind(SymbolIdentity identity, Int fieldRange) {
''' + binding + '''        }
    }
    public load(String? first, String? second) {
        var String? coreSource = first
        var String? appVersion = second
        let dependencies = 1
''' + loading + '''    }
    public discover(Package package, Dependency dependency) {
''' + owner + '''        select(File("root"))
''' + selection + '''    }
    public select(File root) {
''' + route + '''    }
    public emit(Args args, String location, Bool git) {
        var String? coreSource = null
        if (git && airship.package.version) { coreSource = location }
        args.effect()
''' + args + '''    }
}
'''
        string = '''package flat
import flat/operators/PlusOperator
class String implements PlusOperator<String, String> {
    public construct(visible native String text) {}
    public startsWith(String prefix) -> Bool => true
    public equals(String other) -> Bool => true
    public plus(String other) -> String => this
}
'''
        plus = 'package flat/operators\ntrait PlusOperator<In, Out> { public plus(In other) -> Out }'
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, text in [('Main.flat', source), ('Support.flat', support), ('String.flat', string),
                               ('PlusOperator.flat', plus)]:
                path = Path(tmp) / name
                path.write_text(text)
                paths.append(path)
            for index, inputs in enumerate((paths, paths[::-1])):
                with self.subTest(order=index):
                    result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-library',
                                             '-o', Path(tmp) / f'{index}.js'], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-900:])
