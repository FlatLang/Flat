"""Exercise owner substitution for both indexer signatures through the public driver."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
FIXTURE = PACKAGE / 'test-fixtures/generic-index-key'
COMPILER = Path(os.environ.get('FLATC_SCRIPT', PACKAGE / 'dist/es6/index.js')).resolve()


class GenericIndexKeyTests(unittest.TestCase):
    def check_program(self, original='', replacement='', diagnostic=None, *, entry="Main"):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            source = (FIXTURE / f'{entry}.flat').read_text()
            if original:
                self.assertEqual(source.count(original), 1)
                source = source.replace(original, replacement)
            main.write_text(source)
            table = FIXTURE / 'Table.flat'
            files = [table, main]
            expected = 'true true true\n'
            if entry == 'TextMain':
                files.append(FIXTURE / 'String.flat')
                expected = 'write\nwrite\nname\n8 name\n'
            for i, inputs in enumerate((files, files[::-1])):
                output = Path(tmp) / f'main{i}.js'
                result = subprocess.run(['node', COMPILER, *inputs, '-target', 'es6',
                                         '-main', f'probe/{entry}', '-o', output], cwd=tmp,
                                        capture_output=True, text=True, timeout=30)
                if diagnostic:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(diagnostic, result.stderr + result.stdout)
                    self.assertFalse(output.exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    run = subprocess.run(['node', output], cwd=tmp, check=True,
                                         capture_output=True, text=True, timeout=10)
                    self.assertEqual(run.stdout, expected)

    def test_canonical_text_keys(self):
        self.check_program(entry='TextMain')
        for key in ['false', 'null', 'table.last().data']:
            self.check_program('table["name"]', f'table[{key}]', 'Argument 0 of', entry='TextMain')

    def test_invalid_compound_operands(self):
        for replacement, diagnostic in [('table[false] += 1', 'Argument 0 of'),
                                        ('table["write"] += false', "Operator '+' is invalid"),
                                        ('table["write"] += null', "Operator '+' is invalid")]:
            with self.subTest(replacement=replacement):
                self.check_program('table["write"] += 1', replacement, diagnostic, entry='TextMain')

    def test_owner_arguments_in_both_source_orders(self):
        self.check_program()

    def test_wrong_key_value_and_null_are_rejected(self):
        for old, new, position in [('table[other]', 'table[item]', 0),
                                   ('table[key]', 'table[item]', 0),
                                   ('] = item', '] = key', 1),
                                   ('table[other]', 'table[null]', 0)]:
            with self.subTest(new=new):
                self.check_program(old, new, f'Argument {position} of')


if __name__ == '__main__':
    unittest.main()
