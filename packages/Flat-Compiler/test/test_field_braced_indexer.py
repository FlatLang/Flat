"""Run the braced indexer fixture through the built public compiler."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class BracedIndexerTests(unittest.TestCase):
    def test_secondary_reads_primary(self):
        bodies = ('this[Int index] => index\n this[Bool flag] -> Int { get { return this[7]; } }',
                  'this[Int index] -> Int { get { return index; } } this[Bool flag] => this[7]\n')
        for body in bodies:
            with self.subTest(body=body), tempfile.TemporaryDirectory() as tmp:
                source, output = Path(tmp, 'Main.flat'), Path(tmp, 'main.js')
                source.write_text('package probe\nclass Buffer { ' + body + ' }\n'
                                  'class Main { public static main() { let n = Buffer()[4]\n'
                                  ' external { console.log(#{n}); } } }')
                subprocess.run(['node', PACKAGE / 'dist/es6/index.js', source, '-target', 'es6',
                                '-main', 'probe/Main', '-o', output], cwd=tmp, check=True,
                               capture_output=True, timeout=60)
                self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), '4\n')

    def test_secondary_key_dispatch(self):
        bodies = ('this[Int index] => index\n this[Bool flag] -> Int { get { return this[7]; } }',
                  'this[Int index] -> Int { get { return index; } } this[Bool flag] => this[7]\n')
        for body in bodies:
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Buffer.flat')
                model.write_text('package probe\nclass Buffer { ' + body + ' }')
                for key in ('true', 'null'):
                    main.write_text('package probe\nclass Main { public static main() { let a = Buffer()[4]\n'
                                    ' let b = Buffer()[' + key + ']\n external { console.log(#{a}, #{b}); } } }')
                    for first, second in ((main, model), (model, main)):
                        with self.subTest(body=body, key=key, first=first.name):
                            out = Path(tmp, first.stem + key + '.js')
                            result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', first, second,
                                                     '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                                    cwd=tmp, capture_output=True, text=True, timeout=90)
                            if key == 'null':
                                self.assertEqual(result.returncode, 1)
                                self.assertIn("Argument 0 of 'null'", result.stdout + result.stderr)
                                self.assertFalse(out.exists())
                            else:
                                self.assertEqual(result.returncode, 0, result.stderr[-500:])
                                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '4 7\n')

    def test_generic_indexed_write_and_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'main.js'
            subprocess.run(['node', PACKAGE / 'dist/es6/index.js',
                            PACKAGE / 'test-fixtures/field-braced-indexer/Main.flat', '-target', 'es6',
                            '-main', 'probe/Main', '-o', output], cwd=tmp, check=True, timeout=30,
                           stdout=subprocess.PIPE)
            result = subprocess.run(['node', output], cwd=tmp, check=True, timeout=10,
                                    capture_output=True, text=True)
            self.assertEqual(result.stdout.strip(), 'same:1')


if __name__ == '__main__':
    unittest.main()
