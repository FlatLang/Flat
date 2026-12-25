"""Qualified static properties in receiverless method defaults."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ITEM = """package probe
class Paths {
    visible static Int current = 42
    static Int hidden = 0
}
"""
MAIN = """package probe
class Main {
    public static init(Int: directory = Paths.current) -> Int { return directory; }
    public static main() {
        let result = Main.init()
        let supplied = Main.init(directory: 7)
        external js { console.log(#{result}, #{supplied}); }
    }
}
"""


class StaticPropertyDefault(unittest.TestCase):
    def check(self, main=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Paths.flat'
            src.write_text(main)
            ext.write_text(ITEM)
            for i, order in enumerate(((src, ext), (ext, src))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         '42 7\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], error[0])
                    self.assertIn(error[1], record['message'])
                    self.assertEqual(Path(record['source']).resolve(), src.resolve())
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     error[2])

    def test_reference_default_dispatch(self):
        model = '''package probe
class Base { public value() -> Int => 1 }
class Child extends Base { override public value() -> Int => 2 }
class Other {}
class Factory {
    public static make() -> Child { external js { console.log('make'); } return Child(); }
    public static other() => Other()
    public static base() => Base()
    public static missing() -> Child? => null
}
'''
        main = '''package probe
class Main {
    read(Base item = Factory.make()) -> Int { return item.value(); }
    public static main() {
        let owner = Main()
        let a = owner.read()
        let b = owner.read(Base())
        external js { console.log(#{a}, #{b}); }
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Factory.flat'
            ext.write_text(model)
            for case, parameter, factory in [('upcast', 'Base', 'make'), ('unrelated', 'Base', 'other'),
                                             ('downcast', 'Child', 'base'), ('nullable', 'Base', 'missing')]:
                source = main.replace('Base item', parameter + ' item').replace('Factory.make', 'Factory.' + factory)
                src.write_text(source.replace('owner.read(Base())', f'owner.read({parameter}())'))
                for i, files in enumerate(((src, ext), (ext, src))):
                    with self.subTest(case=case, first=files[0].name):
                        out = Path(tmp) / f'{case}{i}.js'
                        run = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main',
                                              '-o', out], cwd=tmp, text=True, capture_output=True, timeout=60)
                        log = run.stdout + run.stderr
                        if case == 'upcast':
                            self.assertEqual(run.returncode, 0, log[-900:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                             'make\n2 1\n')
                        else:
                            self.assertNotEqual(run.returncode, 0)
                            self.assertFalse(out.exists())
                            report, = (json.loads(row) for row in log.splitlines()
                                       if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                            self.assertEqual(report['diagnosticCount'], 1)
                            failure = report['terminalFailure']
                            self.assertIn('Method Main.read token 5:', failure)
                            actual = {'unrelated': 'Other', 'downcast': 'Base', 'nullable': 'Child'}[case]
                            self.assertIn(f":class:{actual}' cannot convert to '", failure)
                            self.assertIn(f":class:{parameter}'", failure)
                            if case == 'nullable':
                                self.assertIn("'nullable:class:", failure)

    def test_default(self):
        self.check()

    def test_invalid(self):
        for name, code in [('hidden', 'binding.inaccessible-field'), ('missing', 'binding.unresolved-member')]:
            self.check(MAIN.replace('Paths.current', 'Paths.' + name),
                       (code, name, (3, 41, 3, 47 + len(name))))
