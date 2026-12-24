"""Canonical String concatenation formats missing text without relaxing calls."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_guard_write
from test_constructor_text import STRING
from test_interpolated_constructor import PLUS

MAIN = '''package probe
class Main {
    public static left() -> String {
        external js { console.log("left"); }
        return "failure: "
    }
    public static read(String? message) -> String? {
        external js { console.log("read"); }
        return message
    }
    public static report(String? message) {
        let result = left() + read(message)
        external js { console.log(#{result.text}); }
    }
    public static main() {
        report("boom")
        report(null)
    }
}
'''


class NullablePlus(unittest.TestCase):
    def test_effects(self):
        test_guard_write.GuardWrite.check(self, MAIN, support=STRING, extra=[PLUS],
            expected='left\nread\nfailure: boom\nleft\nread\nfailure: null\n')
        reverse = MAIN.replace('left() + read(message)', 'read(message) + left()')
        test_guard_write.GuardWrite.check(self, reverse, support=STRING, extra=[PLUS],
            expected='read\nleft\nboomfailure: \nread\nleft\nnullfailure: \n')

    def test_direct_overload(self):
        overloaded = STRING.replace('    public plus', '''    public plus(String? other) -> String { return "direct" }
    public plus''')
        test_guard_write.GuardWrite.check(self, MAIN, support=overloaded, extra=[PLUS],
            expected='left\nread\ndirect\nleft\nread\ndirect\n')

    def test_required_call_and_nontext_remain_strict(self):
        source = '''package probe
class Other {}
class Main {
    public static join(String prefix, TYPE value) -> String { return EXPR; }
    public static main() {}
}
'''
        direct = source.replace('TYPE', 'String?').replace('EXPR', 'prefix.plus(value)')
        test_guard_write.GuardWrite.check(self, direct,
            ('type.call-no-match', "No overload of 'plus'", (4, 73, 4, 79), (24, 25)), support=STRING, extra=[PLUS])
        for kind in ('Int?', 'Other?', 'native String?'):
            main = source.replace('TYPE', kind).replace('EXPR', 'prefix + value')
            with tempfile.TemporaryDirectory() as tmp:
                files = [Path(tmp, name) for name in ('Main.flat', 'String.flat', PLUS[0])]
                for path, body in zip(files, (main, STRING, PLUS[1])):
                    path.write_text(body)
                for order in (files, files[::-1]):
                    with self.subTest(kind=kind, first=order[0].name):
                        out = order[0].with_suffix('.js')
                        run = subprocess.run(['node', test_guard_write.CLI, *order, '-target', 'es6',
                                              '-main', 'probe/Main', '-o', out], cwd=tmp, text=True,
                                             capture_output=True, timeout=60)
                        self.assertEqual(run.returncode, 1)
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in (run.stdout + run.stderr).splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['cleanupSettled'])
                        self.assertIn('Method Main.join token 9: String addition requires a declared text conversion contract',
                                      report['terminalFailure'])
