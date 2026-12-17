"""Escaped template text must not change the boundary of a later statement."""
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = r'''package probe
class Main {
    public static main() {
        let value = 7
        let template = "#{value}: \#{literal ? \"yes\" : \"no\"} \#{open"
        let bracket = "[label ["
        external js { console.log(#{template}, #{bracket}); }
    }
}
'''


class EscapedTemplate(unittest.TestCase):
    def test_literal_and_active_markers(self):
        for escaped in (True, False):
            with self.subTest(escaped=escaped), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                out = Path(tmp) / 'main.js'
                src.write_text(SOURCE if escaped else SOURCE.replace(r'\#{open', '#{open'))
                result = subprocess.run(['node', COMPILER, src, '-target', 'es6', '-main',
                                         'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                        text=True, timeout=90)
                log = (result.stdout + result.stderr)[-1000:]
                if escaped:
                    self.assertEqual(result.returncode, 0, log)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                     '7: #{literal ? "yes" : "no"} #{open [label [\n')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('diagnosticCount":1', log)
                    self.assertFalse(out.exists())
