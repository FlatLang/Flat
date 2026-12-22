"""The receiver is evaluated before its effects invalidate condition captures."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
TOOLS = '''package lib
class Tools { public construct(visible Int n) {} public join(Int width) -> Int { return n + width } public static wrapLine(Tools value, Int width, Int indent = 0) -> Tools { return value } }
'''
MAIN = '''package lib
import static lib/Tools
class Main {
    public static check(Tools? description, Int width) -> Int {
        if (let summary = description) {
            return wrapLine(summary, width).join(width)
        }
        return 0
    }
    public static main() {
        let result = check(Tools(40), 2)
        external js { console.log(#{result}); }
    }
}
'''


class ReceiverFlow(unittest.TestCase):
    def check(self, main=MAIN, error=None, tools=TOOLS, end_column=44, start_column=20, name="wrapLine"):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Tools.flat'
            src.write_text(main)
            ext.write_text(tools)
            for i, order in enumerate(((src, ext), (ext, src))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'lib/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         '42\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    record, = report['records']
                    self.assertEqual(record['code'], error)
                    self.assertIn(f"'{name}'", record['message'])
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (6, start_column, 6, end_column))

    def test_chain(self):
        self.check()

    def test_invalid_capture(self):
        self.check(MAIN.replace('if (let summary = description) {', 'let summary = description; if (true) {'),
                   error='type.call-no-match')
        self.check(MAIN.replace('description) {', 'description) { wrapLine(summary, width);')
                   .replace('return wrapLine(summary, width)', 'return wrapLine(description, width)'),
                   error='type.call-no-match', end_column=48)

    def test_guard_snapshot_after_call(self):
        self.check(MAIN.replace('description) {', 'description) { wrapLine(summary, width);'))

    def test_guard_with_interpolated_argument(self):
        source = MAIN.replace('wrapLine(summary, width).join(width)', 'render("value=#{width}", summary).join(width)')
        tools = TOOLS.replace('public static wrapLine', 'public static render(String label, Tools value) -> Tools { return value } public static wrapLine')
        self.check(source, tools=tools)

    def test_immutable_writes(self):
        assignment = 'summary = Tools(40)'
        for statement in (assignment, f'let saved = ({assignment})'):
            for setup, close in [('let summary = Tools(40)', ''),
                                 ('if (let summary = description) { while (summary.n > 0) {', ' } }')]:
                source = MAIN.replace('if (let summary = description) {', setup).replace(
                    'return wrapLine(summary, width).join(width)\n        }', statement + close)
                start = 13 + statement.index(assignment)
                with self.subTest(statement=statement, setup=setup):
                    self.check(source, error='binding.immutable-local', name='summary',
                               start_column=start, end_column=start + len(assignment))

    def test_mutable_writes(self):
        self.check(MAIN.replace('return wrapLine(summary, width).join(width)', """var item = summary
            item = Tools(39)
            let stored = (item = Tools(item.n + 1))
            return item.join(width)"""))

    def test_immutable_guard_on_backedge(self):
        self.check(MAIN.replace('return wrapLine(summary, width).join(width)', """var n = 38
            while (n < summary.n) { n++; }
            return n + width"""))
