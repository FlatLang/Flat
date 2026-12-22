"""Only selected source text acquires canonical storage at a static call."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
STRING = '''package flat
class String {
    public construct(native String text) {
        external js { console.log(#{text}); }
    }
}
'''
MAIN = '''package flat
class Main {
    static success(String text) -> String => text
    static choose(Bool negative, native String raw) -> String {
        return success(negative ? "-0" : "0")
    }
    public static main() {
        choose(true, "native")
        choose(false, "native")
    }
}
'''


class ConditionalTextArgumentTests(unittest.TestCase):
    def check_choice(self, choice, expected=None):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            main.write_text(MAIN.replace('negative ? "-0" : "0"', choice))
            string = Path(tmp) / 'String.flat'
            string.write_text(STRING)
            for i, inputs in enumerate(((main, string), (string, main))):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = result.stdout + result.stderr
                if expected is None:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("No overload of 'success'", log)
                    self.assertIn("Argument 0 of 'builtin:String' is incompatible", log)
                    self.assertFalse(out.exists())
                else:
                    self.assertEqual(result.returncode, 0, log[-1200:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)

    def test_only_selected_arm_constructs(self):
        self.check_choice('negative ? "-0" : "0"', '-0\n0\n')
        self.check_choice('negative ? "-0" : (negative ? "unused" : "0")', '-0\n0\n')

    def test_qualified_write_in_try(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            string = Path(tmp) / 'String.flat'
            string.write_text(STRING)
            for argument in ('"previous"', 'raw', '42'):
                main.write_text('''package flat
class Sink {
    public static write(Int key, String value) {
        external js { console.log(#{key}); }
    }
}
class Main {
    public static main() { Main().run("native") }
    public run(native String raw) {
        let key = 7
        try { Sink.write(key, ARG); } finally { external js { console.log("done"); } }
    }
}
'''.replace('ARG', argument))
                for i, files in enumerate(((main, string), (string, main))):
                    out = Path(tmp) / f'out-{len(argument)}-{i}.js'
                    result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if argument == '"previous"':
                        self.assertEqual(result.returncode, 0, log[-1200:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'previous\n7\ndone\n')
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn("No overload of 'write'", log)
                        self.assertIn('"code":"type.call-no-match"', log)
                        end = 15 + len(f'Sink.write(key, {argument})')
                        self.assertIn(f'"startLine":11,"startColumn":15,"endLine":11,"endColumn":{end},', log)
                        self.assertFalse(out.exists())

    def test_native_arms_stay_native(self):
        self.check_choice('negative ? raw : "0"')
        self.check_choice('negative ? "-0" : raw')


if __name__ == '__main__':
    unittest.main()
