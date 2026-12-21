"""Exercise applied listeners, captured receivers and generic payloads together."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TOKENIZER = '''package app
class Tokenizer {
    public static main() { Tokenizer().run(EventStream()) }
    public run(EventStream input) =>
        EventStream().on("start", (_, stream) => {
            let engine = ZEngine()
            input.on<Item>("data", (data) => {
                let chunk = engine.tokenize(data)
                stream.record(chunk)
                stream.emit("data", data)
                stream.record(data)
            })
            stream.finish()
        })
}
'''
EVENTSTREAM = '''package app
class EventStream {
    public on<T>(String name, action(T data, EventStream stream)) => this {
        let item = Item(7)
        external js { #{action}(#{item}, #{this}); }
    }
    public finish() {}
    public record(Item data) { let value = data.value; external js { console.log(#{value}); } }
    public emit<T>(String name, T data) => data
}
'''
ITEM = '''package app
data class Item { visible Int value }
'''
STRING = '''package flat
class String { visible Int count
 public construct(native String value) {} }
'''
ZENGINE = '''package app
class ZEngine { public tokenize(Item data) => EventStream().emit("data", data) }
'''


class NestedListener(unittest.TestCase):
    def check(self, source=TOKENIZER, *, end=None):
        with tempfile.TemporaryDirectory() as tmp:
            names = ('Tokenizer', 'EventStream', 'Item', 'String', 'ZEngine')
            files = [Path(tmp, name + '.flat') for name in names]
            for path, text in zip(files, (source, EVENTSTREAM, ITEM, STRING, ZENGINE)):
                path.write_text(text)
            for index, order in enumerate((files, files[::-1])):
                with self.subTest(first=order[0].name):
                    out = Path(tmp, f'{index}.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'app/Tokenizer', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if end is None:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '7\n7\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(Path(record['source']).resolve(), files[0].resolve())
                    self.assertEqual(record['code'], 'type.call-no-match')
                    self.assertEqual(record['range'], dict(startLine=5, startColumn=9, endLine=14,
                                                          endColumn=11, startTokenIndex=29, endTokenIndex=end))

    def test_nested_delivery(self):
        self.check()

    def test_rejected_listeners(self):
        for old, new, end in [('<Item>', '<Int>', 102), ('<Item>', '<Item, Item>', 104),
                              ('"start"', 'false', 102), ('stream.emit("data"', 'stream.emit(false', 102),
                              ('engine.tokenize', 'engine.missing', 102), ('(data) =>', '(data, s, extra) =>', 106)]:
            with self.subTest(replacement=new):
                self.check(TOKENIZER.replace(old, new), end=end)
