"""Declared nullable text inside a constructor interpolation, through Node."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_guard_write
from test_constructor_text import STRING

PLUS = ('PlusOperator.flat', 'package flat/operators\ntrait PlusOperator<In, Out> { public plus(In other) -> Out }')
SUPPORT = '''package probe
class Exception {
    public construct(visible String? message = "") {
        let text = message ?: "empty"
        external js { console.log(#{text.text}); }
    }
}
class ErrorInfo {
    public construct(visible String? detail) {}
    visible String? message => read()
    public read() -> String? {
        external js { console.log("read"); }
        return detail
    }
}
'''
MAIN = '''package probe
class Main {
    public static report(String name, ErrorInfo error) {
        Exception("Method #{name} token 42: #{error.message}")
    }
    public static main() {
        report("run", ErrorInfo("failed"))
        report("run", ErrorInfo(null))
    }
}
'''


class InterpolatedConstructor(unittest.TestCase):
    def test_message(self):
        test_guard_write.GuardWrite.check(self, MAIN, support=SUPPORT,
            extra=[('String.flat', STRING), PLUS], expected='read\nMethod run token 42: failed\nread\nMethod run token 42: null\n')

    def test_single_nullable_segment(self):
        test_guard_write.GuardWrite.check(self, MAIN.replace('Method #{name} token 42: ', ''),
            support=SUPPORT, extra=[('String.flat', STRING), PLUS], expected='read\nfailed\nread\nnull\n')

    def test_native_overload_wins(self):
        support = SUPPORT.replace('class Exception {', '''class Exception {
    public construct(native String raw) { external js { console.log("native"); } }''')
        test_guard_write.GuardWrite.check(self, MAIN, support=support,
            extra=[('String.flat', STRING), PLUS], expected='read\nnative\nread\nnative\n')

    def test_rejected_storage(self):
        for case, argument in [('native', 'raw'), ('shadow', '"value #{n}"')]:
            main = '''package probe
SHADOW
class Exception { public construct(String? message) {} }
class Main {
    public static run(native String raw, Int n) { Exception(ARG); }
    public static main() { run("raw", 42); }
}
'''.replace('SHADOW', 'class String { public construct(native String text) {} }' if case == 'shadow' else '').replace('ARG', argument)
            with tempfile.TemporaryDirectory() as tmp:
                files = [Path(tmp, name) for name in ('Main.flat', 'String.flat')]
                for path, source in zip(files, (main, 'package flat\nclass String { public construct(native String text) {} }')):
                    path.write_text(source)
                for order in (files, files[::-1]):
                    with self.subTest(case=case, first=order[0].name):
                        out = order[0].with_suffix('.js')
                        run = subprocess.run(['node', test_guard_write.CLI, *order, '-target', 'es6',
                                              '-main', 'probe/Main', '-o', out], cwd=tmp,
                                             text=True, capture_output=True, timeout=60)
                        self.assertEqual(run.returncode, 1)
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in (run.stdout + run.stderr).splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['cleanupSettled'])
                        self.assertIn("type.call-no-match: No overload of 'Exception'", report['terminalFailure'])
                        self.assertIn('actual=(builtin:String)', report['terminalFailure'])
                        owner = 'Main.flat' if case == 'shadow' else 'String.flat'
                        self.assertIn(owner + '@compiler-input:class:2:declaration:class:String', report['terminalFailure'])
