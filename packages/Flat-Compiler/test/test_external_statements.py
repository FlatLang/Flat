"""Exercise statement holes through the rebuilt compiler and generated Node program."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'


class ExternalStatements(unittest.TestCase):
    def compile_probe(self, body, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'Main.flat'
            source.write_text('''package probe
class CancellationException { construct() {} }
class Main {
    var Bool completed = false
    Bool fixed = false
    public run() { let stream = Main(); let options = Option(false); external { ''' + body + ''' } }
    public static main() { let item = Main(); item.run(); }
    public static format(String value) -> String { return value }
    public async emit(Int value) -> Int { return value + 1 }
}
class Option {
    construct(visible Bool data) {}
    public map(func(Option)->Bool select) -> Option { return Option(select(this)) }
}
''')
            output = Path(tmp) / 'probe.js'
            result = subprocess.run(['node', COMPILER, source, '-target', 'es6', '-main',
                                     'probe/Main', '-o', output], cwd=tmp, timeout=60,
                                    text=True, capture_output=True)
            log = result.stdout + result.stderr
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, log)
                self.assertFalse(output.exists())
                return next(json.loads(line) for line in log.splitlines()
                            if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
            self.assertEqual(result.returncode, 0, log[-1200:])
            return subprocess.check_output(['node', output], cwd=tmp, timeout=10, text=True)

    def test_arrow_in_external_projection(self):
        self.assertEqual(self.compile_probe('''const value = #{options.map((option) => option.data == false).data};
            #{completed = options.map(option => !option.data).data};
            console.log(value, #{completed});'''), 'true true\n')

        self.compile_probe('console.log(#{options.map((Int option) => option.data).data});',
                           "No overload of 'map'")

    def test_invalid_external_arrow(self):
        for arrow, marked in [('=>', ')'), ('= >', '=')]:
            with self.subTest(arrow=arrow):
                line = '    #{options.map((option) ' + arrow + ')};'
                report = self.compile_probe('\n' + line, 'invalid-expression-syntax')
                record, = report['records']
                span = record['range']
                column = line.rindex(marked) + 1
                self.assertEqual((span['startLine'], span['startColumn'], span['endColumn']),
                                 (7, column, column + 1))
                self.assertEqual(span['endTokenIndex'], span['startTokenIndex'] + 1)

    def test_external_local_before_else(self):
        source = '''package probe
class Main {
    static choose(Bool flag) -> Int {
        if (flag) {
            let external = 42
            return external
        } else { return 7 }
    }
    public static main() {
        let a = choose(true)
        let b = choose(false)
        external js { console.log(#{a}, #{b}); }
    }
}
'''
        # Unary + is valid; the missing operand is at the end of the expression.
        self.check_following_block(source, 'return 7', 'return +', '42 7', (7, 26, 26))

    def test_external_receiver_before_next_method(self):
        source = '''package probe
class Result {
    construct(visible Int code) {}
}
class Main {
    static previous() -> Int {
        let external = Result(41)
        return external.code
    }
    static next() -> Int {
        return previous() + 1
    }
    public static main() {
        let answer = next()
        external js { console.log(#{answer}); }
    }
}
'''
        self.check_following_block(source, 'previous() + 1', 'previous() + *', '42', (11, 29, 30))

    def check_following_block(self, source, valid, invalid, expected, error_span):
        for operand in (valid, invalid):
            with self.subTest(operand=operand), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(source.replace(valid, operand))
                output = src.with_suffix('.js')
                result = subprocess.run(['node', COMPILER, src, '-target', 'es6', '-main', 'probe/Main',
                                         '-o', output], cwd=tmp, timeout=60, text=True, capture_output=True)
                log = result.stdout + result.stderr
                if operand == valid:
                    self.assertEqual(result.returncode, 0, log[-900:])
                    self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), expected + '\n')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(output.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    record, = report['records']
                    self.assertEqual(record['code'], 'invalid-expression-syntax')
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endColumn']), error_span)

    def test_external_member_suppression(self):
        self.assertEqual(self.compile_probe('''(() => {
            const result = #{stream.emit(41)$};
            console.log(typeof result.then);
            result.then(value => console.log(value));
        })();'''), 'function\n42\n')

    def test_external_suppression_diagnostics(self):
        for hole in ('stream.emit$', 'stream.emit(1)$$', '$', 'stream.emit(1) + 2$'):
            with self.subTest(hole=hole):
                report = self.compile_probe('\n    #{' + hole + '};', 'suppression')
                self.assertTrue(report['complete'])
                record, = report['records']
                self.assertEqual(record['code'], 'invalid-external-suppression')
                span = record['range']
                self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                 (7, 6 + len(hole), 7, 7 + len(hole)))
                self.assertEqual(span['endTokenIndex'], span['startTokenIndex'] + 1)

    def test_nested_string_in_external_call(self):
        self.assertEqual(self.compile_probe('console.log(#{Main.format("#{completed}/#{fixed}")});'),
                         'false/false\n')

    def test_nested_string_diagnostic(self):
        body = '\n    console.log(#{Main.format("#{completed +}")});'
        report = self.compile_probe(body, 'Expected primitive expression')
        self.assertTrue(report['complete'])
        record, = report['records']
        self.assertEqual(record['code'], 'invalid-expression-syntax')
        span = record['range']
        column = body.splitlines()[1].index('}') + 1
        self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                         (7, column, 7, column))
        self.assertEqual(span['endTokenIndex'], span['startTokenIndex'] + 1)

    def test_assignment_in_callback(self):
        self.assertEqual(self.compile_probe('''console.log(#{completed});
            (() => { #{completed = true}; })(); console.log(#{completed});'''), 'false\ntrue\n')

    def test_throw_in_branch(self):
        self.assertEqual(self.compile_probe('''try {
            if (false) { #{throw CancellationException()}; }
            console.log('before'); #{throw CancellationException()}; console.log('after');
        } catch (error) { console.log('caught'); }'''), 'before\ncaught\n')

    def test_diagnostics_stay_in_code_token(self):
        for hole, error, marked in [('completed =', 'Expected statement operand', ''),
                                    ('throw', 'Expected statement operand', ''),
                                    ('missing = true', 'mutable', 'missing = true'),
                                    ('throw Missing()', "Unknown function 'Missing'", 'Missing()')]:
            with self.subTest(hole=hole):
                report = self.compile_probe('\n    #{  ' + hole + '};', error)
                record, = report['records']
                self.assertTrue(record['source'].endswith('/Main.flat'))
                span = record['range']
                end = 9 + len(hole)
                self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                 (7, end - len(marked), 7, end))
                self.assertEqual(span['endTokenIndex'], span['startTokenIndex'] + 1)

    def test_reject_invalid_statements(self):
        for hole, error in [('fixed = true', 'mutable'),
                            ('completed = null', 'type mismatch'), ('throw 1', 'throwable'),
                            ('completed = true; completed = false', 'Unexpected token')]:
            with self.subTest(hole=hole):
                self.compile_probe('#{' + hole + '};', error)
