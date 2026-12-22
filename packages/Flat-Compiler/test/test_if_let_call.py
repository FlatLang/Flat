"""Immutable if-let snapshots survive calls, not their original nullable sources."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
READER = '''package app
class Reader {
    public static read(Item? input, Sink sink) -> Int {
        if (let found = sink.next(input)) {
            sink.emit(found)
            let n = found.value
            return n
        }
        return 0
    }
    public static main() {
        let sink = Sink()
        let hit = read(Item(17), sink)
        let miss = read(null, sink)
        external js { console.log(#{hit}, #{miss}); }
    }
}
'''
SINK = '''package app
class Sink {
    public next(Item? input) => input { external js { console.log("next"); } }
    public emit(Item item) { external js { console.log("emit"); } }
}
'''
ITEM = '''package app
data class Item { visible Int value }'''


class IfLetCall(unittest.TestCase):
    def check(self, source=READER, error=None, span=None, expected='next\nemit\nnext\n17 0\n'):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp, name + '.flat') for name in ('Reader', 'Sink', 'Item')]
            for path, text in zip(files, (source, SINK, ITEM)):
                path.write_text(text)
            for index, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{index}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'app/Reader', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(Path(record['source']).resolve(), files[0].resolve())
                    self.assertEqual(record['code'], error)
                    line, column, end, first, last = span
                    self.assertEqual(record['range'], dict(startLine=line, startColumn=column, endLine=line,
                                                          endColumn=end, startTokenIndex=first, endTokenIndex=last))

    def test_single_evaluation_and_presence(self):
        self.check()

    def test_nested_present_snapshots(self):
        source = READER.replace('sink.emit(found)\n            let n = found.value\n            return n', '''if (let second = input) {
                sink.emit(found)
                return found.value + second.value
            }''')
        self.check(source, expected='next\nemit\nnext\n34 0\n')

    def test_nested_loop(self):
        self.check(READER.replace('let n = found.value', '''var Int n = 0
            if ((let lines = found.value) > 0) {
                while (n < found.value) { n++; }
            } else { return found.value; }'''))

    def test_rejected_reads(self):
        member = 'binding.unresolved-member'
        self.check(READER.replace('found.value', 'input.value'), member, (6, 21, 32, 41, 44))
        self.check(READER.replace('found.value', 'found.other'), member, (6, 21, 32, 41, 44))
        self.check(READER.replace('sink.emit(found)', 'sink.emit(input)'), 'type.call-no-match', (5, 13, 17, 32, 33))
        self.check(READER.replace('return 0', 'return found.value'), 'binding.unresolved-reference', (9, 16, 21, 48, 49))
        self.check(READER.replace('if (let found = sink.next(input))', 'var found = sink.next(input)\n        if (found)'),
                   member, (7, 21, 32, 42, 45))
        self.check(READER.replace('}\n        return 0', '} else { return found.value; }'), member, (8, 25, 36, 50, 53))
