"""Compile the actual allocation emitter's parent guard with nullable plan evidence."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGES = Path(__file__).resolve().parents[2]
CLI = PACKAGES / 'Flat-Compiler/dist/es6/index.js'
EMITTER = PACKAGES / 'Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6ConstructorPlanEmitter.flat'
PLAN = '''package sample
class Edge {
    public argumentValues() -> Int => 41
    public parameterSlots() -> Int => 1
}
class Plan { public construct(visible Edge? parentCall) {} }
class BoundExpression {}
'''
MAIN = '''package sample
class Main {
    public static read(Plan plan) -> Int {
GUARD
            var Int index = 0
            while (index < 1) { index++ }
            return arguments + parent.parameterSlots()
        }
        return 0
    }
    public static main() {
        let root = read(Plan(null))
        let child = read(Plan(Edge()))
        external js { console.log(#{root}, #{child}); }
    }
}
'''


class ConstructorParent(unittest.TestCase):
    def test_root_and_derived_parent_read(self):
        source = EMITTER.read_text()
        start = source.index('\n', source.index('var String parentSetup')) + 1
        end = source.index('\n', source.index('parent.argumentValues()', start))
        guard = source[start:end]
        unsafe = '''        if (plan.parentCall) {
            let parent = plan.parentCall
            let arguments = parent.argumentValues()'''
        with tempfile.TemporaryDirectory() as tmp:
            main, plan = Path(tmp, 'Main.flat'), Path(tmp, 'Plan.flat')
            plan.write_text(PLAN)
            for case, block in [('actual', guard), ('unchecked', unsafe)]:
                main.write_text(MAIN.replace('GUARD', block))
                for i, order in enumerate(((main, plan), (plan, main))):
                    with self.subTest(case=case, first=order[0].name):
                        out = Path(tmp, f'{case}{i}.js')
                        result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                                 'sample/Main', '-o', out], cwd=tmp, text=True,
                                                capture_output=True, timeout=60)
                        log = result.stdout + result.stderr
                        if case == 'actual':
                            self.assertEqual(result.returncode, 0, log[-900:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '0 42\n')
                            continue
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        report, = (json.loads(row) for row in log.splitlines()
                                   if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'])
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.call-no-match')
                        self.assertIn("'argumentValues'", record['message'])
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        span = record['range']
                        self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                         (6, 29, 6, 35))
