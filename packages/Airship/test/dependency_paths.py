"""Run the dependency path map through a built Flat compiler."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

AIRSHIP = Path(__file__).resolve().parents[1]
CLI = AIRSHIP.parent / 'Flat-Compiler/dist/es6/index.js'
SERVICE = AIRSHIP / 'src/flat/airship/services/DependencyService.flat'
MAIN = '''package probe
import flat/datastruct/list/Array
class Main {
    public static get(String baseLocation, String[] paths) -> String[] {
        BODY
    }
    public static main() {
        let paths = get("base", Array<String>("main", "tests"))
        let a = paths.first.data
        let b = paths.second.data
        external { console.log(#{a}, #{b}); }
    }
}
'''
SUPPORT = {
    'Array': '''package flat/datastruct/list
class Array<E> {
    public construct(visible E first, visible E second) {}
    public map<Out>(mapFunc(E x, Int i, Array<E> array) -> Out) -> Out[] {
        return Array<Out>(mapFunc(first, 0, this), mapFunc(second, 1, this))
    }
}
''',
    'String': '''package flat
import flat/operators/PlusOperator
class String implements PlusOperator<String, String> {
    visible native String data
    public construct(native String value) { data = value }
    public equals(String other) -> Bool { external { return #{data} === #{other.data}; } return false }
    public plus(String other) -> String { native var String joined; external { #{joined} = #{data} + #{other.data}; } return String(joined) }
}
''',
    'Plus': '''package flat/operators
trait PlusOperator<In, Out> { public plus(In other) -> Out }
''',
}


class DependencyPaths(unittest.TestCase):
    def test_package_cache_snapshot(self):
        source = (AIRSHIP / 'src/flat/airship/Airship.flat').read_text()
        hit = source.split('cliArgs.useLinksArg.enabled}"', 1)[1].split('        } else {', 1)[0]
        program = '''package probe
class Main {
    public static read(Cache packageCache) -> Payload? {
        let cacheKey = 1
        let flatJsonFile = Manifest()
        let log = Logger()
        var Payload? package
BODY
        } else {
            external { console.log("miss"); }
            package = null
        }
        return package
    }
    public static main() {
        let original = Payload()
        let hit = read(Cache(Airship(original)))
        let miss = read(Cache(null))
        external { console.log(#{hit} === #{original}, #{miss} === null); }
    }
}
'''
        support = {'Cache': '''package probe
class Exception { public construct(String message) {} }
class Manifest { visible String normalizedLocation => "local" }
class Logger { public trace(String message) { external { console.log("trace"); } } }
class Payload {}
class Airship { public construct(visible Payload package) {} }
class Cache {
    public construct(visible Airship? entry) {}
    public containsKey(Int key) -> Bool { external { console.log("check"); } return entry != null }
    this[Int key] -> Airship? {
        get {
            external { console.log("lookup", #{key}); }
            return entry
        }
    }
}
'''}
        self.check_cases(program, support, [(hit, None)], expected='check\ntrace\nlookup 1\ncheck\nmiss\ntrue true\n')

    def test_package_source_selection(self):
        package = (AIRSHIP / 'src/flat/airship/Package.flat').read_text()
        props = package[package.index('    visible PackageSource? mainSource'):package.index('    public construct')]
        airship = (AIRSHIP / 'src/flat/airship/Airship.flat').read_text()
        listing = airship[airship.index('    visible PackageSource[] sources {'):airship.index('    public static clearCache')]
        support = {
            'Package': 'package probe\nclass Package {\n    public construct(visible Store sources) {}\n' + props + '}',
            'Airship': 'package probe\nclass Airship {\n    public construct(visible Package package) {}\n' + listing + '}',
            'PackageSource': 'package probe\nclass PackageSource { public construct(visible Int id) {} }',
            'String': 'package flat\nclass String { public construct(visible native String text) {} }',
            'Array': '''package flat/datastruct/list
class Array<E> {
    public construct() { external { this.items = []; } }
    public add(E item) { external { this.items.push(#{item}); } }
}''',
            'Store': '''package probe
class Store {
    public construct() { external { this.data = {}; } }
    public containsKey(String key) -> Bool {
        external { console.log("has", #{key.text}); return #{key.text} in this.data; }
        return false
    }
    this[String key] -> PackageSource? {
        get { external { console.log("get", #{key.text}); return this.data[#{key.text}] ?? null; } return null }
        set(PackageSource value) { external { console.log("set", #{key.text}); this.data[#{key.text}] = #{value}; } }
    }
}''',
        }
        program = '''package probe
class Main {
    public static main() {
        let p = Package(Store())
        let a = p.mainSource
        let b = p.defaultSource
        BODY
        let t = PackageSource(2)
        let m = PackageSource(1)
        p.testSource = t
        let c = p.defaultSource
        let cached = Airship(p)
        let first = cached.sources
        p.mainSource = m
        let d = p.defaultSource
        let both = cached.sources
        external {
            console.log(#{a} === null, #{b} === null, #{c} === #{t}, #{d} === #{m},
                        #{first}.items.length === 1 && #{first}.items[0] === #{t},
                        #{both}.items.length === 2 && #{both}.items[0] === #{m} && #{both}.items[1] === #{t});
        }
    }
}'''
        cases = [('', None)]
        for name in ('mainSource', 'testSource'):
            cases.append(('let x = p.' + name + '.id',
                          ('binding.unresolved-member', "Unknown member 'id' on 'nullable:", 7, 32, 35, 40, 17)))
            for rhs, end, last in [('null', 28, 37), ('Store()', 31, 39)]:
                cases.append(('p.' + name + ' = ' + rhs,
                              ('type.call-no-match', f"No overload of '{name}='", 7, end, 32, last, 9)))
        self.check_cases(program, support, cases,
                         expected=('get main\nhas main\nhas test\nset test\nhas main\nhas test\nget test\n'
                                   'get main\nget test\nset main\nhas main\nget main\nget main\nget test\n'
                                   'true true true true true true\n'))

    def test_package_manifest_inputs(self):
        source = (AIRSHIP / 'src/flat/airship/Package.flat').read_text()
        # Exclude unrelated convenience accessors; keep the constructor and readers together.
        source = (source[:source.index('    visible PackageSource? mainSource')]
                  + source[source.index('    public construct'):])
        support = {
            'Package': source.replace('data class {', 'data class Package {').replace(
                'import flat/airship/services', 'import flat/airship/services/DependencyService'),
            'DependencyService': 'package flat/airship/services\nclass DependencyService {}',
            'Object': 'package flat\nclass Object {}',
            'String': '''package flat
class String extends Object {
    public construct(visible native String text) {}
    public equals(String other) -> Bool { external { return #{text} === #{other.text}; } return false }
}''',
            'Exception': '''package flat/airship
class Exception { public construct(String message) { external { throw Error(#{message.text}); } } }''',
            'PackageSource': '''package flat/airship
import flat/airship/services/DependencyService
import flat/datastruct/HashMap
class PackageSource {
    public construct(DependencyService service, String key, HashMap<String, Object> map) {
        external { console.log("source"); }
    }
}''',
            'Pair': 'package flat/datastruct\nclass Pair<K,V> { public construct(visible K key, visible V value) {} }',
            'HashMap': '''package flat/datastruct
class HashMap<K,V> extends Object {
    public construct(visible Pair<K,V>? entry = null) {}
    this[String key] -> Object? {
        get {
            external {
                const k = #{key.text};
                if (["assets", "scripts", "sources"].includes(k)) console.log(k);
                return this.items?.[k] ?? null;
            }
            return null
        }
    }
    public mapValues<Out>(func(Pair<K, V> x, Int i, HashMap<K, V> map) -> Out) -> HashMap<K, Out> {
        let result = HashMap<K, Out>()
        let pair = entry
        if (pair != null) {
            let value = func(pair, 0, this)
            external { #{result}.mapped = #{value}; }
        }
        return result
    }
}''',
            'Array': '''package flat/datastruct/list
class Array<E> extends Object {
    public construct() { external { this.items = []; this.pos = 0; } }
    public add(E value) { external { this.items.push(#{value}); } }
    visible Array<E> iterator => this
    visible Bool hasNext { get { external { return this.pos < this.items.length; } return false } }
    visible E stepNext { get { external { return this.items[this.pos++]; } } }
}''',
        }
        program = '''package probe
import flat/airship/Package
import flat/airship/services/DependencyService
import flat/datastruct/HashMap
import flat/datastruct/Pair
class Main {
    public static check(String mode) {
        let map = HashMap<String, Object>()
        let scripts = HashMap<String, Object>()
        let String name = "main"
        let entries = HashMap<String, Object>(Pair<String, Object>(name, scripts))
        let paths = Array<Object>()
        let String a = "a"
        external {
            const key = process.argv[2] || #{mode.text};
            const bad = key.endsWith("0") ? 0 : false;
            #{paths}.items = [#{a}, #{a}];
            if (key === "valid") #{map}.items = {assets: #{paths}, scripts: #{scripts}, sources: #{entries}};
            if (key === "null") #{map}.items = {assets:null, scripts:null, sources:null};
            if (key.startsWith("sources")) #{map}.items = {sources:bad};
            if (key.startsWith("assets")) #{map}.items = {assets:bad};
            if (key.startsWith("scripts")) #{map}.items = {scripts:bad};
            if (key.startsWith("element")) {
                #{paths}.items[1] = key === "elementNull" ? null : bad;
                #{map}.items = {assets: #{paths}};
            }
        }
        let p = Package(DependencyService(), map)
        let assets = p.assets
        let commands = p.scripts
        let sources = p.sources
        external {
            #{paths}.items[0] = null;
            console.log(#{assets}.items.length, #{assets}.items.every(v => v === #{a}),
                        #{commands} === null, #{commands} === #{scripts}, !!#{sources}.mapped);
        }
    }
    public static main() {
        check("missing")
        check("null")
        check("sourcesFalse")
        check("sources0")
        check("valid")
    }
}'''
        reads = 'assets\nscripts\nsources\n'
        failures = []
        for suffix in ('False', '0'):
            failures.extend([('assets' + suffix, 'assets\n', 'Invalid package assets: expected an array'),
                             ('scripts' + suffix, 'assets\nscripts\n', 'Invalid package scripts: expected an object'),
                             ('element' + suffix, 'assets\n', 'Invalid package asset: expected a string')])
        failures.append(('elementNull', 'assets\n', 'Invalid package asset: expected a string'))
        self.check_cases(program, support, [('', None)], failures=failures,
                         expected=(reads + '0 true true false false\n') * 4 + reads + 'source\n2 true false true true\n')

    def test_default_export_nullable_flag(self):
        source = (AIRSHIP / 'src/flat/airship/DefaultExport.flat').read_text()
        # Keep both delegating constructors intact. Observe the terminal store.
        source = source.replace('data class {', 'data class DefaultExport {').replace(
            '    ) {}', '    ) { external { console.log("delegate"); } }', 1)
        support = {
            'DefaultExport': source,
            'Object': 'package flat\nclass Object {}',
            'Bool': 'package flat/primitive\nclass Bool extends Object { public construct(public Bool value) {} }',
            'Exception': '''package flat/airship
class Exception { public construct(String message) { external { throw Error("invalid export"); } } }
''',
            'String': '''package flat
class String extends Object {
    public construct(visible native String text) {}
    public equals(String other) -> Bool { external { return #{text} === #{other.text}; } return false }
}
''',
            'HashMap': '''package flat/datastruct
class HashMap<K, V> extends Object {
    public construct(visible String path, visible Object? item, visible Bool present, visible Bool located = true) {}
    public containsKey(String key) -> Bool { return key == "location" ? located : present }
    this[String key] -> Object? {
        get {
            external { console.log(#{key.text}); }
            if (key == "location") return path
            return item
        }
    }
}
''',
        }
        program = '''package probe
import flat/airship/DefaultExport
import flat/datastruct/HashMap
class Main {
    public static show(DefaultExport x) {
        let flag = x.staticImport
        let location = x.location
        external { console.log(#{location.text}, #{flag}); }
    }
    public static via(Object value) -> DefaultExport => DefaultExport(value)
    public static wrong() -> Bool { external { return process.argv[2] === "wrong"; } return false }
    public static missing() -> Bool { external { return process.argv[2] === "missing"; } return false }
    public static main() {
        let String plain = "plain"
        if (wrong()) show(via(HashMap<String, Object>("wrong", plain, true)))
        if (missing()) show(via(HashMap<String, Object>("missing", null, false, false)))
        show(DefaultExport(HashMap<String, Object>("absent", null, false)))
        show(via(HashMap<String, Object>("false", Bool(false), true)))
        show(via(HashMap<String, Object>("true", Bool(true), true)))
        show(via(HashMap<String, Object>("sentinel", null, true)))
        show(via(plain))
        show(DefaultExport("direct", true))
    }
}
'''
        self.check_cases(program, support, [('', None)],
                         expected=('location\ndelegate\nabsent false\n'
                                   'location\nstatic\ndelegate\nfalse false\n'
                                   'location\nstatic\ndelegate\ntrue true\n'
                                   'location\nstatic\ndelegate\nsentinel false\n'
                                   'delegate\nplain false\ndelegate\ndirect true\n'),
                         failures=[('wrong', 'location\nstatic\n', 'Invalid checked reference cast'),
                                   ('missing', '', 'invalid export')])

    def test_map_result(self):
        actual = next(line.strip() for line in SERVICE.read_text().splitlines() if 'return paths.map' in line)
        cases = [
            (actual, None),
            ('return paths.map<String>({ baseLocation.data })', ('type.call-no-match', "No overload of 'map'", 5, 56, 31, 44)),
            ('return paths.map<String>({ true })', ('type.call-no-match', "No overload of 'map'", 5, 43, 31, 42)),
            ('let result = paths.map({ baseLocation.data })\n        return result',
             ('type.return', 'Array<builtin:String>', 6, 22, 44, 45)),
        ]
        self.check_cases(MAIN, SUPPORT, cases)

    def test_exclusion_result(self):
        actual = next(line.strip() for line in SERVICE.read_text().splitlines()
                      if 'return source.excludedSources.map' in line)
        program = MAIN.replace('String[] paths', 'Source source').replace(
            'Array<String>("main", "tests")',
            'Source(Array<ExcludedSource>(ExcludedSource("main"), ExcludedSource("tests")))')
        support = dict(SUPPORT, Source='''package probe
class Source { public construct(visible ExcludedSource[] excludedSources) {} }
''', ExcludedSource='''package probe
class ExcludedSource { public construct(visible String location) {} }
''')
        cases = [
            (actual, None),
            ('return source.excludedSources.map<String>({ _.location.data })',
             ('type.call-no-match', "No overload of 'map'", 5, 71, 29, 46)),
            ('let result = source.excludedSources.map({ _.location.data })\n        return result',
             ('type.return', 'Array<builtin:String>', 6, 22, 46, 47)),
        ]
        self.check_cases(program, support, cases)

    def test_nullable_source_trace(self):
        actual = next(line.strip() for line in SERVICE.read_text().splitlines()
                      if 'log.trace("Found source for' in line)
        program = '''package probe
class Main {
    public static run(Log log, Child childship, PackageSource? packageSource) {
        BODY
    }
    public static main() {
        let child = Child(File("base"))
        run(Log(), child, PackageSource())
        run(Log(), child, null)
    }
}
'''
        support = {
            'String': SUPPORT['String'], 'Plus': SUPPORT['Plus'],
            'Object': '''package flat
class Object { public toString() -> String { external { console.log("read"); } return "source" } }
''',
            'PackageSource': 'package probe\nclass PackageSource extends Object { public construct() {} }',
            'Child': 'package probe\nclass Child { public construct(visible File packageLocation) {} }',
            'File': 'package probe\nclass File { public construct(visible String normalizedLocation) {} }',
            'Log': '''package probe
class Log {
    public trace(lazy Object value, Bool: newLine = true) {
        let s = (String)value
        external { console.log(#{s.data}); }
    }
}
''',
        }
        unsafe = 'log.trace("Found source for #{childship.packageLocation.normalizedLocation} with source #{packageSource.toString()}")'
        cases = [(actual, None), (unsafe, ('semantic.primitive-expression', "No overload of 'toString'", 4, 123, 24, 25, 99))]
        self.check_cases(program, support, cases,
                         'read\nFound source for base with source source\nFound source for base with source null\n')

    def test_npm_install_arguments(self):
        service = SERVICE.read_text()
        start = service.index('        let packageToInstall')
        actual = service[start:service.index('        if (response.exitCode', start)]
        program = '''package probe
class Main {
    public static async run(NpmDependency dependency, Ctx airship, Ctx cliArgs, Logger log) {
BODY    }
HELPER
    public static async main() {
        let a = Ctx(Flag(false), File("cwd"))
        let b = Ctx(Flag(true), File("cwd"))
        run(NpmDependency("pkg", "latest"), a, a, Logger(null))
        run(NpmDependency("@scope/pkg", "1.2"), a, a, Logger(5))
        run(NpmDependency("pkg", "latest"), a, b, Logger(6))
    }
}
'''
        support = {
            'String': SUPPORT['String'], 'Plus': SUPPORT['Plus'],
            'Logger': '''package probe
class Logger {
    visible static Int DEBUG = 5
    public construct(visible Int? loggingLevel) {}
}
''',
            'NpmDependency': '''package probe
class NpmDependency { public construct(visible String packageName, visible String version) {} }
''',
            'Ctx': 'package probe\nclass Ctx { public construct(visible Flag quietArg, visible File packageLocation) {} }',
            'Flag': 'package probe\nclass Flag { public construct(visible Bool enabled) {} }',
            'File': 'package probe\nclass File { public construct(visible String location) {} }',
            'Npm': '''package probe
class Npm {
    public static async install(String packageName, String: workingDirectory = "default", Bool: silent = false) -> Int {
        external { console.log(#{packageName.data}, #{workingDirectory.data}, #{silent}); }
        return 0
    }
}
''',
        }
        helper = next(line for line in service.splitlines() if 'static belowDebug(' in line)
        program = program.replace('HELPER', helper)
        cases = [(actual, None),
                 (actual.replace('airship.packageLocation.location', 'true'),
                  ('type.call-no-match', "No overload of 'install'", 12, 35, 54, 55, 31)),
                 (actual.replace('silent:', 'quiet:'),
                  ('type.call-no-match', "No overload of 'install'", 13, 76, 60, 74, 13))]
        self.check_cases(program, support, cases, 'pkg cwd true\n@scope/pkg@1.2 cwd false\npkg cwd true\n')

    def test_clone_arguments(self):
        service = SERVICE.read_text()
        start = service.index('        let clone = Git.clone(')
        actual = service[start:service.index('        if (clone.exitCode', start)]
        helper = next(line for line in service.splitlines() if 'static belowDebug(' in line)
        program = '''package probe
class Main {
    public static async run(String url, String branch, File flatPackageDir, Cli cliArgs, Logger log) {
BODY    }
HELPER
    public static async main() {
        let dir = File("out dir")
        let cli = Cli(Flag(false))
        run("repo", "main", dir, cli, Logger(null))
        run("repo", "tag", dir, cli, Logger(5))
        run("repo", "dev", dir, Cli(Flag(true)), Logger(6))
    }
}
'''.replace('HELPER', helper)
        support = {
            'File': 'package probe\nclass File { public construct(visible String normalizedLocation) {} }',
            'Cli': 'package probe\nclass Cli { public construct(visible Flag quietArg) {} }',
            'Flag': 'package probe\nclass Flag { public construct(visible Bool enabled) {} }',
            'Logger': '''package probe
class Logger {
    visible static Int DEBUG = 5
    public construct(visible Int? level) {}
    visible Int? loggingLevel => read()
    public read() -> Int? { external { console.log("read"); } return level }
}
''',
            'Git': '''package probe
class Git {
    public static async clone(String url, Int: depth = 0, String? : outputDirectory = null,
        String? : branch = null, String: workingDirectory = "cwd", Bool: silent = false) -> Int {
        external { console.log(#{url}, #{depth}, #{outputDirectory}, #{branch}, #{workingDirectory}, #{silent}); }
        return 0
    }
}
''',
        }
        cases = [(actual, None),
                 (actual.replace('depth: 1', 'depth: true'),
                  ('type.call-no-match', "No overload of 'clone'", 6, 24, 37, 38, 20))]
        self.check_cases(program, support, cases,
                         'read\nrepo 1 out dir main cwd true\nread\nrepo 1 out dir tag cwd false\nrepo 1 out dir dev cwd true\n')

    def test_clone_parent(self):
        service = SERVICE.read_text().split('public async cloneGitDependency(', 1)[1]
        setup = service.split('let flatPackageDir = File(dependency.getLocation())', 1)[1].split(
            '        if (flatPackageDir.getChild', 1)[0]
        program = '''package probe
class Main {
    public static async prepare(File flatPackageDir) {BODY    }
    public static async main() {
        prepare(File("pkg", File("parent", null)))
    }
}
'''
        support = {
            'File': '''package probe
class File {
    public construct(visible String location, visible File? parent) {}
    public getParent() -> File? { external { console.log("parent"); } return parent }
    public async mkdirs() { external { console.log("mkdir"); } }
}
''',
            'ExecutionFailureException': '''package probe
class ExecutionFailureException { public construct(String message) {} }
''',
        }
        self.check_cases(program, support, [(setup, None)], 'parent\nmkdir\n')

    def test_link_parent(self):
        service = SERVICE.with_name('InstallService.flat').read_text()
        body = service.split('async installAndLink(', 1)[1].split(
            'let flatPackageDir = File(dependency.getLocation())', 1)[1].split('\n    }', 1)[0]
        program = '''package probe
class Main {
    public static async link(File flatPackageDir, Args cliArgs) {BODY
    }
    public static postInstallPackage(File dir, Bool: install = true) { external { console.log("post", #{install}); } }
    public static async main() { link(File("pkg"), Args(Arg("local"))) }
}
'''
        support = {
            'System': 'package probe\nclass System { visible static String workingDirectory = "cwd" }',
            'Args': 'package probe\nclass Args { public construct(visible Arg installLinkArg) {} }',
            'Arg': 'package probe\nclass Arg { public construct(visible String value) {} }',
            'File': '''package probe
class File {
    public construct(visible String location) {}
    public getParent() -> File? {
        external { console.log("parent"); if (process.argv[2] === "missing") return null; }
        return File("parent")
    }
    public async mkdirs() { external { if (process.argv[2] === "mkdir") throw Error("mkdir failed"); console.log("mkdir"); } }
    public async symbolicLinkTo(File target) { external { if (process.argv[2] === "link") throw Error("link failed"); console.log("link", #{target.location}); } }
}
''',
            'ExecutionFailureException': 'package probe\nclass ExecutionFailureException { public construct(String msg) { external { console.log(#{msg}); } } }',
        }
        cases = [(body, None), ('\n        flatPackageDir.getParent().mkdirs()',
                 ('semantic.primitive-expression', "No overload of 'mkdirs'", 4, 44, 17, 26, 9))]
        failures = [('missing', 'parent\nGit dependency directory has no parent: pkg\n', ''),
                    ('mkdir', 'parent\n', 'mkdir failed'), ('link', 'parent\nmkdir\n', 'link failed')]
        self.check_cases(program, support, cases, 'parent\nmkdir\nlink cwd/local\npost false\n', failures)

    def test_script_directory(self):
        service = SERVICE.with_name('RunScriptService.flat').read_text()
        setup = service.split('public async runScript(String script) {', 1)[1].split('        let cmd =', 1)[0]
        execute = service.split('let status = AirshipProcess.execute(', 1)[1].split('\n                    }', 1)[0]
        program = '''package probe
class Main {
    public static async run(Airship airship, String script, Cli cliArgs, String[] fullCmd) {BODY
        let status = AirshipProcess.execute(EXECUTE
    }
    public static async main() {
        run(Airship(Package(Scripts())), "test", Cli(Flag(true)), ["node", "a b.js"])
    }
}
'''.replace('EXECUTE', execute)
        support = {
            'Airship': '''package probe
class Airship {
    public construct(visible Package package) {}
    visible File flatJsonFile => File("manifest")
    visible File packageLocation => directory()
    public directory() -> File { external { console.log("cwd"); } return File("validated") }
}
''',
            'Package': 'package probe\nclass Package { public construct(visible Scripts scripts) {} }',
            'Scripts': '''package probe
class Scripts {
    public containsKey(String key) -> Bool { external { return process.argv[2] !== "missing"; } return false }
}
''',
            'File': '''package probe
class File {
    public construct(visible String location) {}
    public getParent() -> File? { external { throw Error("unexpected lookup"); } return null }
}
''',
            'Cli': 'package probe\nclass Cli { public construct(visible Flag quietArg) {} }',
            'Flag': 'package probe\nclass Flag { public construct(visible Bool enabled) {} }',
            'InvalidScriptException': 'package probe\nclass InvalidScriptException { public construct(String msg) { external { console.log(#{msg}); } } }',
            'ExecutionFailureException': 'package probe\nclass ExecutionFailureException { public construct(String msg) { external { console.log(#{msg}); } } }',
            'AirshipProcess': '''package probe
class AirshipProcess {
    public static async execute(String[] args, String cwd, Bool: silent = false) -> Int {
        external { console.log(JSON.stringify(#{args}), #{cwd}, #{silent}); if (process.argv[2] === "fail") return 7; }
        return 0
    }
}
''',
        }
        unsafe = setup.replace('airship.packageLocation.location', 'airship.flatJsonFile.getParent().location')
        cases = [(setup, None), (unsafe, ('binding.unresolved-member', "Unknown member 'location'", 8, 73, 53, 62, 32))]
        output = 'cwd\n["node","a b.js"] validated true\n'
        self.check_cases(program, support, cases, output, [
            ('missing', "Script command 'test' is not defined\n", ''),
            ('fail', output + 'Script exited with exit code 7\n', ''),
        ])

    def test_uninstall_directory(self):
        body = SERVICE.read_text().split('async uninstallGitDependency(GitDependency dependency) {', 1)[1].split('\n    }', 1)[0]
        program = '''package probe
class Main {
    public async uninstall(GitDependency dependency) {BODY
    }
    public async uninstallPackageDirectory(File dir) { external { console.log("remove", #{dir.id}); } }
    public static async main() {
        Main().uninstall(GitDependency(true, File(1)))
        Main().uninstall(GitDependency(false, File(2)))
    }
}
'''
        support = {
            'GitDependency': '''package probe
class GitDependency {
    public construct(visible Bool isWorkspace, visible File directory) {}
    public getFlatPackageDirectory() -> File? {
        external { console.log("lookup"); if (process.argv[2] === "missing") return null; }
        return directory
    }
}
''',
            'File': 'package probe\nclass File { public construct(visible Int id) {} }',
            'InvalidCommandException': '''package probe
class InvalidCommandException { public construct(String message) { external { console.log(#{message}); } } }
''',
        }
        unsafe = '\n        uninstallPackageDirectory(dependency.getFlatPackageDirectory())'
        cases = [(body, None), (unsafe, ('type.call-no-match', "No overload of 'uninstallPackageDirectory'",
                                         4, 72, 13, 21, 9))]
        self.check_cases(program, support, cases, 'lookup\nremove 2\n',
                         [('missing', 'lookup\nGit dependency is not an installed Flat package\n', '')])

    def test_setup_cache_directory(self):
        service = SERVICE.with_name('SetupService.flat').read_text()
        body = service.split('let existingDependency = ', 1)[1].split('\n', 1)[1].split('        let airshipDependency', 1)[0]
        program = '''package probe
class Main {
    public static check(GitDependency existingDependency) {BODY    }
    public static main() {
        check(GitDependency(null))
        check(GitDependency(File(false)))
        check(GitDependency(File(true)))
    }
}
'''
        support = {
            'GitDependency': '''package probe
class GitDependency {
    public construct(visible File? directory) {}
    visible Int airship = 7
    public isFlatPackage() -> Bool { return directory != null }
    public getFlatPackageDirectory() -> File? { external { console.log("lookup"); } return directory }
}
''',
            'File': 'package probe\nclass File { public construct(visible Bool exists) {} }',
            'Airship': 'package probe\nclass Airship { public static clearCache(Int id) { external { console.log("clear", #{id}); } } }',
        }
        unsafe = '\n        if (existingDependency.isFlatPackage() && existingDependency.getFlatPackageDirectory().exists) {}\n'
        cases = [(body, None), (unsafe, ('binding.unresolved-member', "Unknown member 'exists'", 4, 102, 21, 28, 51))]
        self.check_cases(program, support, cases, 'lookup\nlookup\nlookup\nclear 7\n')

    def test_dependency_factory_owner(self):
        def call(service, factory):
            source = SERVICE.with_name(service + 'Service.flat').read_text()
            line = next(line for line in source.splitlines() if '.' + factory + '(' in line)
            start = line.index('.' + factory) - len('DependencyService')
            return line[start:line.index(')', start) + 1].replace('(package)', '(spec)')

        get = call('GetPackage', 'getDependencyFromPackage')
        install = call('Install', 'getDependencyFromPackage')
        reinstall = call('Reinstall', 'getDependencyFromUrl')
        program = '''package probe
class Main {
    public static async run(DependencyService dependencyService, String dependencyName, String spec) {
        let dependency = BODY
        dependencyService.isDependencyInstalled(dependency)
    }
    public static async main() { run(DependencyService(), "get", "other") }
}
'''
        support = {'DependencyService': '''package probe
class DependencyService {
    public static async getDependencyFromPackage(String spec, Bool useLinks = true) -> String {
        external { console.log("package", #{spec}, #{useLinks}); }
        return spec
    }
    public static async getDependencyFromUrl(String url, Bool useLinks = true) -> String {
        external { console.log("url", #{url}, #{useLinks}); }
        return url
    }
    public isDependencyInstalled(String name) { external { console.log("check", #{name}); } }
}
'''}
        cases = [(get, None),
                 ('dependencyService.getDependencyFromPackage(dependencyName, useLinks: false)',
                  ('type.call-no-match', "No overload of 'getDependencyFromPackage'", 4, 101, 23, 33, 26)),
                 ('dependencyService.getDependencyFromUrl(spec)',
                  ('type.call-no-match', "No overload of 'getDependencyFromUrl'", 4, 43, 23, 24, 26))]
        self.check_cases(program, support, cases, 'package get false\ncheck get\n')
        self.check_cases(program, support, [(install, None)], 'package other true\ncheck other\n')
        self.check_cases(program, support, [(reinstall, None)], 'url other true\ncheck other\n')

    def test_github_link_policy(self):
        expansion = next(line.strip() for line in SERVICE.read_text().splitlines()
                         if 'return getDependencyFromUrl("git@github.com:' in line)
        program = '''package probe
class Main {
    public static async expand(String url, Bool useLinks = true) -> Bool {
        BODY
    }
    public static async getDependencyFromUrl(String url, Bool useLinks = true) -> Bool {
        external { console.log(#{url.data}, #{useLinks}); }
        return useLinks
    }
    public static async main() {
        expand("github:A/B", false)
        expand("github:A/B")
    }
}
'''
        string = SUPPORT['String'].replace('    public plus', '''    public substring(Int start) -> String {
        native var String result
        external { #{result} = #{data}.slice(#{start}); }
        return String(result)
    }
    public plus''')
        self.check_cases(program, {'String': string, 'Plus': SUPPORT['Plus']}, [(expansion, None)],
                         'git@github.com:A/B false\ngit@github.com:A/B true\n')

    def test_optional_main_class(self):
        service = SERVICE.with_name('InitService.flat').read_text()
        start = service.index('        let ', service.index('.orElse(defaultDefaultTarget)'))
        answer = service[start:service.index('        writeFlatJson(', start)]
        program = '''package probe
class Main {
    public static async run(String input) {
BODY        if (mainClass != null) create(mainClass)
        else { external { console.log("skip"); } }
    }
    public static create(String name) { external { console.log(#{name.data}); } }
    public static async main() { run(""); run("   "); run("  app/Main  ") }
}
'''
        # Substitute only the interactive read, leaving normalization and the optional result intact.
        prompt = answer[answer.index('question('):answer.index('.trim()')].rstrip()
        answer = answer.replace(prompt, 'input')
        string = SUPPORT['String'].replace('    public plus', '''    visible Int count => size()
    public size() -> Int { external { return #{data}.length; } return 0 }
    public trim() -> String {
        native var String result
        external { console.log("trim"); #{result} = #{data}.trim(); }
        return String(result)
    }
    public orElse(String value) -> String { return count == 0 ? value : this }
    public plus''')
        cases = [(answer, None),
                 ('        let mainClass = input.trim().orElse(null)\n',
                  ('type.call-no-match', "No overload of 'orElse'", 4, 30, 17, 18, 25))]
        self.check_cases(program, {'String': string, 'Plus': SUPPORT['Plus']}, cases,
                         'trim\nskip\ntrim\nskip\ntrim\napp/Main\n')

    def check_cases(self, program, support, cases, expected='base/main base/tests\n', failures=()):
        for body, error in cases:
            for reverse in (False, True):
                with self.subTest(body=body, reverse=reverse), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    main = root / 'Main.flat'
                    main.write_text(program.replace('BODY', body))
                    files = [main]
                    for name, source in support.items():
                        files.append(root / (name + '.flat'))
                        files[-1].write_text(source)
                    if reverse:
                        files.reverse()
                    out = root / 'out.js'
                    result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main',
                                             '-o', out], cwd=root, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-800:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         expected)
                        for mode, stdout, stderr in failures:
                            failed = subprocess.run(['node', out, mode], capture_output=True, text=True, timeout=10)
                            self.assertNotEqual(failed.returncode, 0, mode)
                            self.assertEqual(failed.stdout, stdout, mode)
                            self.assertIn(stderr, failed.stderr, mode)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertFalse(Path(str(out) + '.flat-incremental.json.lock').exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'] and report['cleanupSettled'])
                    record, = report['records']
                    code, message, line, end, first, last, *start = error
                    self.assertEqual(record['code'], code)
                    self.assertIn(message, record['message'])
                    self.assertEqual(Path(record['source']).resolve(), main.resolve())
                    self.assertEqual(record['range'], dict(startLine=line, startColumn=start[0] if start else 16, endLine=line,
                                                           endColumn=end, startTokenIndex=first, endTokenIndex=last))


if __name__ == '__main__':
    unittest.main()
