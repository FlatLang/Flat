"""Replay Declaration Index cache paths with nullable reads and required writes."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, ROOT

INDEX = ROOT / 'Flat-Declaration-Index/src/flat/semantic/declarations'


def method(owner, name):
    source = (INDEX / (owner + '.flat')).read_text()
    start = source.index('    public ' + name + '(')
    return source[start:source.index('\n    }', start) + 6]


MODEL = '''package probe
class Table {
    var VALUE? entry
    this[String key] -> VALUE? {
        get { external js { console.log("read"); } return entry; }
        set(VALUE next) { external js { console.log("write"); } entry = next; }
    }
}
class PackageIdentity { public construct(String project, String name) {} }
class SourceSnapshotIdentity { public construct(visible String value) {} }
class PackageDeclarationPartition {
    public construct(PackageIdentity id) { external js { console.log("create"); } }
}
class SourceDeclarationPartition {
    public construct(SourceSnapshotIdentity snapshot) { external js { console.log("create"); } }
}
class PendingDeclarationLookup {}
class PendingDeclarationLookups {
    public construct() { external js { console.log("create"); } }
    public add(PendingDeclarationLookup lookup) { external js { console.log("add"); } }
}
'''
MAIN = '''package probe
class Main {
    var Table FIELD = Table()
    visible String projectValue => "workspace"
METHOD
    public static main() {
        let index = Main()
CALLS
    }
}
'''


class DeclarationPartitions(unittest.TestCase):
    def check(self, main, model, expected=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, support = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
            src.write_text(main)
            support.write_text(model)
            for first, second in ((src, support), (support, src)):
                with self.subTest(first=first.name):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main',
                                          'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                         text=True, timeout=60)
                    log = run.stdout + run.stderr
                    if expected is None:
                        self.assertNotEqual(run.returncode, 0)
                        self.assertFalse(out.exists())
                        self.assertIn('nullable:class:', log, log[-900:])
                        self.assertIn('incompatible', log, log[-900:])
                    else:
                        self.assertEqual(run.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)

    def test_partitions(self):
        for owner, name, field, value, argument in (
            ('DeclarationIndex', 'package', 'packages', 'PackageDeclarationPartition', '"pkg"'),
            ('PackageDeclarationPartition', 'source', 'sources', 'SourceDeclarationPartition',
             'SourceSnapshotIdentity("file")'),
        ):
            with self.subTest(name=name):
                calls = f'''        let key = {argument}
        let first = index.{name}(key)
        let second = index.{name}(key)
        external js {{ console.log(#{{first}} === #{{second}}); }}'''
                main = MAIN.replace('FIELD', field).replace('METHOD', method(owner, name)).replace('CALLS', calls)
                self.check(main, MODEL.replace('VALUE', value), 'read\ncreate\nwrite\nread\ntrue\n')

    def test_waiters(self):
        body = method('DeclarationScope', 'resolveLookup').split('        if (!sealed) {\n')[1].split('        } else if')[0]
        resolve = '''    var Int pendingCount = 0
    public resolveLookup(String name, PendingDeclarationLookup completion) {
''' + body + '    }'
        calls = '''        index.resolveLookup("x", PendingDeclarationLookup())
        index.resolveLookup("x", PendingDeclarationLookup())'''
        main = MAIN.replace('FIELD', 'pending').replace('METHOD', resolve).replace('CALLS', calls)
        self.check(main, MODEL.replace('VALUE', 'PendingDeclarationLookups'), 'read\ncreate\nwrite\nadd\nread\nadd\n')

    def test_nullable_writes_rejected(self):
        for value in ('PackageDeclarationPartition', 'SourceDeclarationPartition', 'PendingDeclarationLookups'):
            with self.subTest(value=value):
                main = MAIN.replace('FIELD', 'entries').replace('METHOD', '''    public copy(String key) {
        let missing = entries[key]
        entries[key] = missing
    }''').replace('CALLS', '        index.copy("absent")')
                self.check(main, MODEL.replace('VALUE', value))
