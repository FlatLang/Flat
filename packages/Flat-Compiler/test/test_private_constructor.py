"""Constructor access follows the selected declaration, not its overload set."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'dist/es6/index.js'
BOX = '''class Box {
    private construct(Int value) { external js { console.log("private"); } }
    public construct(Bool flag) => this(7)
    public static make() -> Box => Box(7)
}'''


class PrivateConstructor(unittest.TestCase):
    def check(self, sources, body, output=None, error='binding.private-constructor', site=None,
              main_span=None):
        sources = dict(sources, Main='class Main {\n    public static main() {\n        ' + body + '\n    }\n}')
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, source in sources.items():
                path = Path(tmp, name + '.flat')
                path.write_text('package probe\n' + source + '\n')
                files.append(path)
            for i, order in enumerate((files, files[::-1])):
                with self.subTest(body=body, first=order[0].name):
                    out = Path(tmp, f'out{i}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main',
                                             '-o', out], cwd=tmp, capture_output=True, text=True, timeout=90)
                    log = result.stdout + result.stderr
                    if output is None:
                        self.assertFalse(out.exists())
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(error, log, log[-800:])
                        if site:
                            self.assertIn(site, log)
                    else:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        subprocess.run(['node', '--check', out], check=True, timeout=15)
                        run = subprocess.run(['node', '--unhandled-rejections=strict', out], cwd=tmp,
                                             text=True, capture_output=True, timeout=15)
                        self.assertEqual(run.returncode, 0, run.stderr)
                        self.assertEqual(run.stdout, output)

                    if main_span is not None:
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'], report)
                        if output is not None:
                            self.assertEqual(report['diagnosticCount'], 0)
                            self.assertEqual(report['records'], [])
                            continue
                        self.assertEqual(report['diagnosticCount'], 1)
                        record, = report['records']
                        self.assertEqual(record['code'], error)
                        self.assertEqual(Path(record['source']).resolve(), Path(tmp, 'Main.flat').resolve())
                        span = record['range']
                        self.assertEqual((span['startLine'], span['startColumn'],
                                          span['endLine'], span['endColumn']), main_span)

    def test_private_callback_overload(self):
        box = '''class Box {
    private construct(Int n) { external js { console.log("private"); } }
    public construct(Bool flag) { external js { console.log("public"); } }
}'''
        # The same callback body selects a different constructor for each candidate.
        integer = 'public static pick(make(Int n) -> Box) -> Box { return make(1) }'
        boolean = 'public static pick(make(Bool flag) -> Box) -> Box { return make(true) }'
        body = 'let b = Chooser.pick((x) => Box(x))'
        for methods in ((integer,), (boolean,), (integer, boolean), (boolean, integer)):
            with self.subTest(methods=methods):
                chooser = 'class Chooser {\n' + '\n'.join(methods) + '\n}'
                self.check(dict(Box=box, Chooser=chooser), body,
                           output='public\n' if boolean in methods else None,
                           main_span=(4, 37, 4, 43))  # Box(x), not the enclosing callback or pick call

    def test_transfers_and_subclass(self):
        child = 'class Child extends Box { public construct() => super(7) }'
        self.check(dict(Box=BOX, Child=child), 'let a = Box.make()\n        let b = Box(true)\n        let c = Child()',
                   'private\n' * 3)
        child = child[:-1] + '\n    public static build() -> Box => Box(7)\n}'
        self.check(dict(Box=BOX, Child=child), 'let a = Child.build()', site='Child.flat:3:37')

    def test_no_accidental_default(self):
        box = BOX.split('    public construct')[0] + '}'
        self.check(dict(Box=box), 'let a = Box()', error='type.call-no-match')
        self.check(dict(Box=box), 'let a = Box(7)', site='Main.flat:4:17')

    def test_specialization(self):
        box = 'class Box<T> { private construct(T value) {} public construct(Bool flag, Int n) {} }'
        self.check(dict(Box=box), 'let a = Box<Int>(true, 2)', '')
        for call in ('Box<Int>(7)', 'Box<Int>(value: 7)', 'Box(7)'):
            self.check(dict(Box=box), 'let a = ' + call, site='Main.flat:4:17')

    def test_storage(self):
        sources = dict(Item='abstract data class Item {}', Remote='''data class Remote extends Item {
    visible Bool flag
    visible Int key
    private construct(Int value, private Bool enabled = true) {
        external js { console.log("parse"); }
        flag = enabled
        key = value
    }
    public static make() -> Remote => Remote(value: 7, enabled: true)
}''')
        self.check(sources, 'let a = Remote.make()\n        let b = Remote(true, 7)\n        let k = b.key\n        external js { console.log(#{k}); }', 'parse\n7\n')
        for call in ('Remote(7, true)', 'Remote(value: 7, enabled: true)'):
            self.check(sources, 'let a = ' + call, site='Main.flat:4:17')

    def test_schedule(self):
        # Slice the real declaration and factories; omit unrelated Future state and methods.
        source = (ROOT / 'src/flat/compiler/CompilerSourceReadSchedule.flat').read_text()
        schedule = (source[source.index('class CompilerSourceReadSchedule {'):source.index('    var Future')]
                    + source[source.index('    private construct'):source.index('    protected claim')] + '}')
        sources = dict(CompilerSourceReadSchedule=schedule,
                       Exception='class Exception { public construct(String message) {} }')
        self.check(sources, '''let a = CompilerSourceReadSchedule.forward(2)
        let b = CompilerSourceReadSchedule.reverse(3)
        let x = a.capacity
        let y = b.capacity
        external js { console.log(#{x}, #{y}); }''', '2 3\n')
        self.check(sources, 'let a = CompilerSourceReadSchedule(2, true)', site='Main.flat:4:17')

    def test_access_guard(self):
        # Preserve the real nullable declarations and the complete access decision.
        path = ROOT.parent / 'Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveConstructorAccess.flat'
        source = path.read_text()
        guard = source[source.index('        let target = call.target'):source.index('        let range = call.range')]
        support = '''class Identity { public construct(visible Int value) {} }
class Owner { public construct(visible Identity declarationIdentity) {} }
class Context {
    public construct(visible Owner? lexicalType) {}
    public classIdentity(Owner lexical) -> Identity => lexical.declarationIdentity
}
class Signature { public construct(visible Bool privateConstructor, visible Owner? ownerType) {} }
class Call { public construct(visible Signature target) {} }
class Exception { public construct(String message) {} }
class Access {
    public static check(Call call, Context? context, Owner? lexicalOwner) {
''' + guard + '''        external js { console.log("denied"); }
    }
}'''
        self.check(dict(Access=support), '''let owner = Owner(Identity(1))
        let other = Owner(Identity(2))
        let call = Call(Signature(true, owner))
        Access.check(call, null, owner)
        Access.check(call, Context(owner), other)
        Access.check(call, Context(other), owner)
        Access.check(call, null, null)
        Access.check(Call(Signature(false, null)), null, null)''', 'denied\ndenied\n')

    def test_nested_private_call_sites(self):
        for member, call in [
            ('public construct(Box item) {}', 'Outer(Box(7))'),
            ('public construct(Box? item = null) {}', 'Outer(item: Box(value: 7))'),
            ('public construct(make() -> Box) { let item = make() }', 'Outer({ Box(7) })'),
            ('visible Box item = Box(7)', 'Outer()'),
            ('visible static Box item = Box(7)', 'Outer()'),
            ('public construct(Box item = Box(7)) {}', 'Outer()'),
        ]:
            outer = 'class Outer { ' + member + ' }'
            body = 'let a = ' + call
            if 'Box(' in outer:
                site = f'Outer.flat:2:{outer.index("Box(") + 1}'
            else:
                site = f'Main.flat:4:{body.index("Box(") + 9}'
            self.check(dict(Box=BOX, Outer=outer), body, site=site)
