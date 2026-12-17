import ast
from pathlib import Path
import subprocess
import tempfile
import unittest

import dogfood_ecosystem as eco


class InventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = eco.inventory(eco.ROOT)

    def test_complete_and_current(self):
        manifests = subprocess.check_output(
            ['git', 'ls-files', ':(glob)packages/*/flat.json'], cwd=eco.ROOT, text=True)
        self.assertEqual(set(manifests.splitlines()), {r['manifest'] for r in self.rows.values()})
        self.assertEqual(eco.render(self.rows), eco.REPORT.read_text())

    def test_ordinary_membership_matches_independent_gates(self):
        for script, constant in [('stage_bootstrap', 'REQUIRED_SUITES'), ('dogfood_acceptance', 'SUITES')]:
            tree = ast.parse((eco.ROOT / f'packages/Airship/test/{script}.py').read_text())
            suites = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                          and getattr(n.targets[0], 'id', None) == constant)
            self.assertEqual(set(suites), {k for k, r in self.rows.items() if r['ordinary'] == 'required'})
        self.assertEqual(self.rows['IO']['ordinary'], 'provider')
        self.assertEqual(self.rows['Redis']['ordinary'], 'outside')

    def test_dispositions(self):
        for name in ('Svg', 'MySQL', 'Standard-Library'):
            row = self.rows[name]
            self.assertEqual(row['disposition'], 'build-only')
            self.assertNotIn('test', row['build'])
            self.assertIsNone(row['run'])
        self.assertEqual(self.rows['Flat']['build'], ['mvn', '-f', 'packages/Flat/pom.xml', 'install'])
        self.assertNotEqual(self.rows['Flat'], self.rows['Flat-Java-Compiler'])
        self.assertEqual(self.rows['Stability-Test']['disposition'], 'stability')
        self.assertEqual(self.rows['Airship']['run'], ['airship', '--use-links', '-f', 'packages/Airship', 'run', 'test'])
        self.assertIn('--flatc-runtime', self.rows['Datastruct']['build'])

    def test_target_overrides(self):
        self.assertEqual(self.rows['Airship']['script'], 'node dist/test.js')
        self.assertEqual(self.rows['Stability-Test']['script'], 'node dist/es6/test.js')
        self.assertEqual(self.rows['Server']['overlays']['flat.js.json']['sources']['main']
                         ['dependencies'], {'npm:express': 'latest'})

    def test_scoped_dependencies(self):
        self.assertIn('Regex', self.rows['Standard-Library']['closure'])
        self.assertIn('Selenium', self.rows['Stability-Test']['dependencies']['browser'])
        self.assertNotIn('Selenium', self.rows['Stability-Test']['closure'])
        self.assertEqual(self.rows['Flat-Core']['dependencies']['main'], ['Flat'])
        self.assertIn('Flat-Lexer', self.rows['Airship']['dependencies']['char-inspection-test'])
        self.assertNotIn('Flat-Lexer', self.rows['Airship']['closure'])
        self.assertEqual(eco.dependency('git@github.com:FlatLang/IO'), 'IO')
        with self.assertRaises(ValueError):
            eco.dependency('https://github.com/Other/IO.git')

    def test_closure_stops_at_cycles_and_skips_provider_tests(self):
        rows = {'A': dict(run=True, dependencies={'test': ['B']}),
                'B': dict(dependencies={'main': ['C'], 'test': ['D']}),
                'C': dict(dependencies={'main': ['B']})}
        self.assertEqual(eco.closure(rows, 'A'), ['B', 'C'])

    def test_no_untracked_or_missing_entrypoint(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            pkg = root / 'packages/Example'
            pkg.mkdir(parents=True)
            manifest = pkg / 'flat.json'
            manifest.write_text('{"name":"Example","sources":{"main":{"source":"src"},'
                                '"test":{"source":"src/**/*_Test*.flat","mainClass":"example/E_TestSuite"}}}')
            subprocess.run(['git', 'add', 'packages'], cwd=root, check=True)
            entry = pkg / 'src/example/E_TestSuite.flat'
            entry.parent.mkdir(parents=True)
            entry.write_text('public static async main(String[] args) {}')
            with self.assertRaisesRegex(ValueError, 'entrypoint'):
                eco.inventory(root)
            manifest.write_text('{"name":"A","name":"B"}')
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                eco.inventory(root)
