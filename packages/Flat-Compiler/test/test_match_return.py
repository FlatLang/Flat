"""A newline after an inline return starts a separate statement match."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MODEL = '''package probe
class Kind {
    visible static Int COMMENT = 1
    visible static Int WS = 2
}
'''
MAIN = '''package probe
class Main {
    static mark(Int n) -> Int {
        external js { globalThis.trace += #{n}; }
        return n
    }
    static consume(Bool invalid, Int n) {
        if (invalid) return

        match mark(n) {
            Kind.COMMENT =>
            Kind.WS => return
            3 => { mark(4); return }
            5 => mark(6)
            default => mark(7)
        }
        mark(8)
    }
    static select(Int n) -> Int {
        match mark(n) {
            Kind.COMMENT =>
            Kind.WS => return mark(9)
        }
        return 0
    }
    public static main() {
        external js { globalThis.trace = ''; }
        consume(true, 9)
        consume(false, 1)
        consume(false, 2)
        consume(false, 3)
        consume(false, 5)
        consume(false, 0)
        mark(select(1))
        mark(select(2))
        mark(select(0))
        external js { console.log(globalThis.trace); }
    }
}
'''


class MatchReturnTests(unittest.TestCase):
    def test_dispatch(self):
        self.compile_orders(MAIN)

    def test_missing_result(self):
        self.compile_orders(MAIN.replace('return mark(9)', 'return'), invalid=True)

    def compile_orders(self, source, invalid=False):
        for reverse in (False, True):
            with self.subTest(reverse=reverse), tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Kind.flat')
                main.write_text(source)
                model.write_text(MODEL)
                files = [model, main] if reverse else [main, model]
                out = Path(tmp, 'out.js')
                run = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main',
                                      'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                     text=True, timeout=120)
                log = run.stdout + run.stderr
                if not invalid:
                    self.assertEqual(run.returncode, 0, log[-1500:])
                    self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True,
                                                             timeout=10), '123456807819929900\n')
                    continue
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(set(Path(tmp).iterdir()), {main, model})
                frame, = (json.loads(line) for line in log.splitlines()
                          if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                self.assertTrue(frame['complete'] and frame['cleanupSettled'])
                self.assertFalse(frame['cancelled'])
                record, = frame['records']
                self.assertEqual(record['code'], 'type.return')
                self.assertIn("Method 'select' requires a return value", record['message'])
                self.assertEqual(Path(record['source']).resolve(), main.resolve())
                span = record['range']
                self.assertEqual((span['startLine'], span['startColumn'], span['endLine'],
                                  span['endColumn']), (22, 24, 22, 30))
                self.assertEqual(span['endTokenIndex'] - span['startTokenIndex'], 1)
