"""Static initializer arguments must preserve class identity through generated ES6."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Class {}
class Other {}
class Logger {
    public construct(visible Class? owner = null, visible Int: level = 1) {}
}
class Main {
    static Logger log = Logger(Main.class)
    public static main() {
        let result = log.owner
        let level = log.level
        let expected = Main.class
        let other = Other.class
        external js { console.log(#{result} === #{expected}, #{result} !== #{other}, #{level}); }
    }
}
'''


class InitializerMetadata(unittest.TestCase):
    def check(self, source, error=None, threads=1):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            out = src.with_suffix('.js')
            src.write_text(source)
            result = subprocess.run(['node', CLI, src, '-threads', str(threads), '-target', 'es6',
                                     '-main', 'probe/Main', '-o', out], cwd=tmp,
                                    capture_output=True, text=True, timeout=60)
            log = result.stdout + result.stderr
            if error:
                self.assertNotEqual(result.returncode, 0, log)
                self.assertIn(error, log)
                self.assertFalse(out.exists())
                if 'Missing.class' in source:
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'])
                    record, = report['records']
                    self.assertEqual(record['code'], 'binding.type-unresolved')
                    self.assertIn(error, record['message'])
                    self.assertIn('Missing', record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (8, 32, 8, 45))
            else:
                self.assertEqual(result.returncode, 0, log)
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true true 1\n')

    def test_nullable_field_assignment(self):
        source = """package probe
class Main {
    visible Value? runtime
    public construct(Value? input) { runtime = input }
    public static main() { let n = Main(null).runtime; external { console.log(#{n} == null); } }
}
"""
        support = 'package probe\nclass Value {}\n'
        self.check_construction(source, support, 'true\n')
        self.check_construction(source.replace('Value? runtime', 'Value runtime'), support, None,
                                ('binding.field-assignment-type', "Field assignment type mismatch for 'runtime'",
                                 48, 53, 18))

    def test_instance_field_constructor(self):
        source = """package probe
class Main {
    visible Int n = 42
    visible Box box = Box(this, n)
    public construct() {}
    public static main() {
        let item = Main()
        let owner = item.box.owner
        let result = item.box.value
        external { console.log(#{owner} === #{item}, #{result}); }
    }
}
"""
        box = 'package probe\nclass Box { public construct(visible Main owner, visible Int value) {} }\n'
        self.check_construction(source, box, 'true 42\n')
        self.check_construction(source.replace('visible Box', 'static Box'), box, None,
                                ('binding.constructor-argument', "Static method cannot reference 'this'", 26, 30, 16))

    def test_delegated_array(self):
        source = """package probe
import flat/String
class Main {
    public construct(String s) { this(["-f", s]) }
    public construct(String[] values) { external { console.log(#{values}.length); } }
    public construct(Int unrelated) {}
    public static main() { let a = Main("pkg") }
}
"""
        text = 'package flat\nclass String { public construct(native String text) {} }\n'
        self.check_construction(source, text, '2\n')
        self.check_construction(source.replace('"-f", s', '"-f", false'), text, None,
                                ('type.array-element-conversion', "Array element 'primitive:Bool'", 46, 51, 21))

    def check_construction(self, source, support, expected, failure=None):
        with tempfile.TemporaryDirectory() as tmp:
            main, box = Path(tmp, 'Main.flat'), Path(tmp, 'Support.flat')
            main.write_text(source)
            box.write_text(support)
            for files in ((main, box), (box, main)):
                with self.subTest(failure=failure, first=files[0].name):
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
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    record, = report['records']
                    code, message, start, end, token = failure
                    self.assertEqual(record['code'], code)
                    self.assertIn(message, record['message'])
                    self.assertEqual(Path(record['source']).resolve(), main.resolve())
                    self.assertEqual(record['range'], dict(startLine=4, endLine=4, startColumn=start,
                        endColumn=end, startTokenIndex=token, endTokenIndex=token + 1))

    def test_constructor_operand(self):
        template = """package probe
class Main {
    static pick(Int a, Int: extra = 0) -> Int => a + extra
    static make() -> Box { return Box(OPERAND) }
    public static main() { let n = make().n; external js { console.log(#{n}); } }
}
"""
        for operand, code, message, span in [
            ('pick(40, extra: 2)', None, None, None),
            ('pick(40, extra: false)', 'type.call-no-match', "No overload of 'pick'", (55, 60, 39, 40)),
            ('1 + true', 'binding.constructor-argument', "Operator '+' is invalid", (39, 47, 33, 36)),
        ]:
            with self.subTest(operand=operand), tempfile.TemporaryDirectory() as tmp:
                main, box = Path(tmp, 'Main.flat'), Path(tmp, 'Box.flat')
                box.write_text('package probe\nclass Box { public construct(visible Int n) {} }\n')
                main.write_text(template.replace('OPERAND', operand))
                for order in ((main, box), (box, main)):
                    with self.subTest(first=order[0].name):
                        out = order[0].with_suffix('.js')
                        result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main',
                                                 '-o', out], cwd=tmp, text=True, capture_output=True, timeout=60)
                        log = result.stdout + result.stderr
                        self.assertFalse(Path(str(out) + '.flat-incremental.json.lock').exists())
                        if not code:
                            self.assertEqual(result.returncode, 0, log[-800:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n')
                            continue
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'] and report['cleanupSettled'], report)
                        record, = report['records']
                        self.assertEqual(record['code'], code)
                        self.assertIn(message, record['message'])
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        first, end, start_token, end_token = span
                        self.assertEqual(record['range'], dict(startLine=4, endLine=4, startColumn=first,
                            endColumn=end, startTokenIndex=start_token, endTokenIndex=end_token))

    def test_nullable_constructor_argument(self):
        for threads in (1, 3):
            self.check(SOURCE, threads=threads)

    def test_reject_invalid_metadata_arguments(self):
        for source in (SOURCE.replace('Main.class)', 'Missing.class)'),
                       SOURCE.replace('Class? owner', 'Other? owner'),
                       SOURCE.replace('Logger(Main.class)', 'Logger(Main.class, 2)')):
            with self.subTest(source=source):
                self.check(source, "No overload of 'Logger'")
