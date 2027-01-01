"""Static string interpolation uses the declaring field, not a receiver."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
COLOR = '''package probe
class Color {
    static String prefix = "red"
    public static format(String value) => "#{prefix}:#{value}"
    public static shadow(String prefix) => "#{prefix}!"
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let formatted = Color.format("text")
        let local = Color.shadow("local")
        external { console.log(#{formatted}.toString(), #{local}.toString()); }
    }
}
'''


class StaticInterpolation(unittest.TestCase):
    def test_owner_and_shadowing(self):
        with tempfile.TemporaryDirectory() as tmp:
            main, color = Path(tmp, 'Main.flat'), Path(tmp, 'Color.flat')
            main.write_text(MAIN)
            for static in (True, False):
                color.write_text(COLOR if static else COLOR.replace('static String', 'String'))
                for i, files in enumerate(((main, color), (color, main))):
                    with self.subTest(first=files[0].name, static=static):
                        before = set(Path(tmp).iterdir())
                        out = Path(tmp, f'{static}-{i}.js')
                        result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=30)
                        log = result.stdout + result.stderr
                        if static:
                            self.assertEqual(result.returncode, 0, log[-600:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'red:text local!\n')
                        else:
                            self.assertNotEqual(result.returncode, 0)
                            self.assertFalse(out.exists())
                            self.assertEqual(set(Path(tmp).iterdir()), before)
                            report, = (json.loads(row) for row in log.splitlines()
                                       if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                            self.assertTrue(report['complete'], report)
                            self.assertEqual(report['diagnosticCount'], 1)
                            self.assertFalse(report['cancelled'])
                            self.assertTrue(report['cleanupSettled'])
                            record, = report['records']
                            self.assertEqual(record['code'], 'binding.missing-receiver')
                            self.assertEqual(record['message'], "Static method cannot access instance field 'prefix'")
                            self.assertEqual(Path(record['source']).resolve(), color.resolve())
                            self.assertEqual(record['range'], dict(
                                startLine=4, startColumn=46, endLine=4, endColumn=52,
                                startTokenIndex=17, endTokenIndex=18))
