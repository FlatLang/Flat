"""Receiver calls inside constructor external callbacks, in either file order."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package probe
class Main {
    public static main() { let a = Job<Int>(7); let b = Job<Int>(9); }
    public unrelated() {}
}
'''
JOB = '''package probe
class Job<T> {
    public construct(visible Int id) {
        external { Promise.reject(1).catch(() => { #{notify()}; }); }
    }
    notify() { external { console.log(#{id}); } }
}
'''


class ExternalReceiver(unittest.TestCase):
    def probe(self, job, failure=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ('Main.flat', 'Job.flat')]
            for path, text in zip(files, (MAIN, job)):
                path.write_text(text)
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = (result.stdout + result.stderr)[-1100:]
                if failure:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn(failure, log)
                else:
                    self.assertEqual(result.returncode, 0, log)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '7\n9\n')

    def test_static_owner(self):
        source = """package probe
class Main {
    static convert(Int n) -> Int => n + 2
    public static main() {
        let value = 40
        external { console.log(#{convert(value)}); }
    }
}
"""
        for text, span in [(source, None),
                           (source.replace('let value', 'let convert = 1; let value'), (6, 34)),
                           (source.replace('    static convert(Int n) -> Int => n + 2\n', ''), (5, 17))]:
            failure = ('binding.external-function', "Unknown external interpolation function 'convert'",
                       *span, 48) if span else None
            self.check_static(text, 'class Other { public static convert(Int n) -> Int => 0 }', failure)

    def test_static_field_receiver(self):
        source = """package probe
class Main {
    static Reporter log = Reporter()
    public static main() {
        external { console.log(#{log.report(40)}); }
    }
}
"""
        reporter = 'class Reporter { public construct() {} public report(Int x) -> Int => x + 2 }'
        self.check_static(source, reporter, None)
        self.check_static(source.replace('report(40)', 'report(false)'), reporter,
                          ('type.call-no-match', "No overload of 'report' accepts the supplied receiver and arguments",
                           5, 20, 37))

    def test_static_helper_in_instance_callback(self):
        source = """package probe
class Table<K,V> {
    public construct(public Pair<K,V> pair) {}
    static convert(Object value) -> Object => null { return value; }
    public forEach(func(Pair<K,V> x, Int i, Table<K,V> map)) { func(pair, 0, this); }
    public render() {
        forEach({
            external { console.log(#{convert(_x.key)}, #{convert(_x.value)}); }
        })
    }
}
class Main { public static main() { Table<Bool,Int>(Pair<Bool,Int>(true,42)).render(); } }
"""
        pair = ('class Pair<K,V> { public construct(public K key, public V value) {} '
                'public static convert(Object v) -> Object { return v; } }')
        self.check_static(source, pair, None, 'true 42\n')
        self.check_static(source.replace('return value;', 'if (false) return value;'), pair, None, 'null null\n')
        direct = source.replace('        forEach({\n', '').replace('        })\n', '').replace('_x.', 'pair.')
        for text, token in [(direct.replace('static convert', 'static other'), 82),
                            (direct.replace('render() {', 'render() { let convert = 1;'), 87)]:
            self.check_static(text, pair, ('binding.external-function',
                "Unknown external interpolation function 'convert'", 7, token, 55), column=38)

    def check_static(self, text, declaration, failure, output='42\n', column=34):
        with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
            main, other = Path(tmp, 'Main.flat'), Path(tmp, 'Other.flat')
            main.write_text(text)
            other.write_text('package probe\n' + declaration + '\n')
            for files in ((main, other), (other, main)):
                with self.subTest(first=files[0].name):
                    out = files[0].with_suffix('.js')
                    result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main',
                                             '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    report, = (json.loads(line) for line in log.splitlines()
                               if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'] and report['cleanupSettled'], report)
                    self.assertFalse(Path(str(out) + '.flat-incremental.json.lock').exists())
                    if not failure:
                        self.assertEqual(result.returncode, 0, log[-800:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), output)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    record, = report['records']
                    code, message, line, token, end = failure
                    self.assertEqual(record['code'], code)
                    self.assertEqual(record['message'], message)
                    self.assertEqual(Path(record['source']).resolve(), main.resolve())
                    self.assertEqual(record['range'], dict(startLine=line, endLine=line, startColumn=column,
                        endColumn=end, startTokenIndex=token, endTokenIndex=token + 1))

    def test_deferred_receiver(self):
        self.probe(JOB)

    def test_invalid_calls(self):
        self.probe(JOB.replace('notify()}', 'notify(false)}'), 'No overload')
        self.probe(JOB.replace('notify()}', 'unrelated()}'), 'unrelated')
        self.probe(JOB.replace('external { Promise', 'let notify = 1; external { Promise'),
                   'Unknown external interpolation function')


if __name__ == '__main__':
    unittest.main()
