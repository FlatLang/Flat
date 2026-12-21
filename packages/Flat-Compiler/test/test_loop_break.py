"""Structured loop exits keep the nearest owner and unwind cleanup."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package probe
class Main {
    public static main() {
        let result = Work.run()
        external js { console.log(#{result}); }
    }
}
'''
BODY = '''var Int total = 0
        for (i in 0..3) {
            var Int cursor = 0
            while (cursor < 4) {
                try {
                    cursor++
                    if (cursor == 1) continue
                    else if (cursor == 2) { total++; }
                    else { break; }
                } finally { total += 10; }
            }
            total += 100
        }
        for (j in 0..5) {
            if (j == 2) break
            total++
        }
        return total'''


class LoopBreakTests(unittest.TestCase):
    def check_program(self, body, expected=None, code=None):
        source = 'package probe\nclass Work {\n    public static run() -> Int {\n        ' + body + '\n    }\n}\n'
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / 'Work.flat'
            work.write_text(source)
            main = Path(tmp) / 'Main.flat'
            main.write_text(MAIN)
            for i, inputs in enumerate(((main, work), (work, main))):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = result.stdout + result.stderr
                if code:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    record, = next(json.loads(line)['records'] for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertEqual(record['code'], code)
                    self.assertTrue(work.samefile(record['source']))
                    jump = 'continue' if 'continue' in code else 'break'
                    column = source.splitlines()[3].rindex(jump) + 1
                    span = record['range']
                    self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                     (4, column, 4, column + len(jump)))
                else:
                    self.assertEqual(result.returncode, 0, log[-1200:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)

    def test_nearest_loop_and_finally(self):
        self.check_program(BODY, '395\n')

    def test_break_in_match_and_cleanup_branches(self):
        self.check_program('match (1) { 1 => break\n default => break\n }\n return 1;', '1\n')
        self.check_program('while (true) { try { throw "fail"; } catch (String error) { break; } } return 1;', '1\n')
        self.check_program('while (true) { try { let work = 1; } finally { break; } } return 1;', '1\n')

    def test_cleanup_does_not_inherit_completed_loop(self):
        for jump, code in [('break', 'semantic.break-outside-loop-or-switch'),
                           ('continue', 'semantic.continue-outside-loop')]:
            self.check_program('try { while (true) { break; } } finally { ' + jump + '; } return 1;', code=code)


if __name__ == '__main__':
    unittest.main()
