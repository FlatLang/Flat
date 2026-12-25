"""A bare static import must use the selected overload's settled result."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package probe
import static probe/ReadLine
class Main {
    public static async create(String value) {
        if (!boolQuestion(value)) return
        external { console.log('write'); }
    }
    public static async main() {
        create("no")
        create("yes")
    }
}
'''
OWNER = '''package probe
class ReadLine {
    public static async boolQuestion(String value, String? message = null) => Bool.fromString(question(value))
    public static async question(String value) -> String {
        external { console.log(#{value}); }
        return value
    }
}
class Bool {
    public static fromString(String value) => value == "yes" ? true : false
}
'''


class InferredStaticImport(unittest.TestCase):
    def check(self, owner=OWNER, main=MAIN, expected='no\nyes\nwrite\n', error=None):
        with tempfile.TemporaryDirectory() as tmp:
            caller, provider = Path(tmp, 'Main.flat'), Path(tmp, 'ZReadLine.flat')
            caller.write_text(main)
            provider.write_text(owner)
            baseline = None
            for capacity in (1, 3):
                for first, second in ((caller, provider), (provider, caller)):
                    with self.subTest(capacity=capacity, first=first.name):
                        out = Path(tmp, f'{capacity}-{first.stem}.js')
                        run = subprocess.run(['node', CLI, first, second, '-threads', str(capacity),
                                              '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                             cwd=tmp, text=True, capture_output=True, timeout=90)
                        log = run.stdout + run.stderr
                        self.assertFalse(Path(str(out) + '.flat-incremental.json.lock').exists())
                        if not error:
                            self.assertEqual(run.returncode, 0, log[-1200:])
                            if baseline is None:
                                baseline = out.read_bytes()
                            self.assertEqual(out.read_bytes(), baseline)
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)
                            continue
                        self.assertNotEqual(run.returncode, 0, log)
                        self.assertFalse(out.exists())
                        self.assertFalse(Path(str(out) + '.flat-incremental.json').exists())
                        report, = [json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"')]
                        self.assertTrue(report['cleanupSettled'])
                        if error == 'cycle':
                            self.assertIn('cyclic', report['terminalFailure'])
                            continue
                        self.assertTrue(report['complete'])
                        record, = report['records']
                        code, message, column, token = error
                        self.assertEqual((record['code'], record['message']), (code, message))
                        self.assertEqual(Path(record['source']), caller.resolve())
                        self.assertEqual(record['range'], dict(startLine=5, startColumn=column, endLine=5,
                                                               endColumn=33, startTokenIndex=token, endTokenIndex=26))

    def test_async_chain(self):
        self.check()

    def test_wrong_result(self):
        self.check(OWNER.replace('true : false', '1 : 0'),
                   error=('type.unary', "Operator '!' is invalid for 'primitive:Int'", 13, 21))

    def test_wrong_argument(self):
        self.check(OWNER.replace('String value,', 'Int value,').replace('question(value)', 'question("yes")'),
                   error=('type.call-no-match', "No overload of 'boolQuestion' accepts the supplied receiver and arguments", 14, 22))

    def test_ready_exact_overload_beats_pending_optional(self):
        # The optional sibling depends on Main. Waiting for all matches would cycle.
        main = MAIN.replace('class Main {', '''class Main {
    public static response(String text) => text == "yes" ? true : false''')
        owner = OWNER.replace('Bool.fromString(question(value))', '''Main.response(value)
    public static async boolQuestion(String value) -> Bool => false''')
        self.check(owner, main, expected='')

    def test_lexical_method_shadows_pending_import(self):
        main = MAIN.replace('class Main {', '''class Main {
    public static response(String text) => text == "yes" ? true : false
    public static boolQuestion(String value) -> Bool => true''')
        self.check(OWNER.replace('Bool.fromString(question(value))', 'Main.response(value)'),
                   main, expected='write\nwrite\n')

    def test_import_cycle_cannot_publish_a_result(self):
        main = MAIN.replace('class Main {', '''class Main {
    public static async response(String text) => boolQuestion(text)''')
        self.check(OWNER.replace('Bool.fromString(question(value))', 'Main.response(value)'),
                   main, error='cycle')
