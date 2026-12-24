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
