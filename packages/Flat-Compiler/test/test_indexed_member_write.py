"""Indexed receiver writes at newline boundaries, through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

COMPILER = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Entry {
    visible var Int value = 0
}
class Root {
    public construct(visible Entry target) {}
    this[String key] -> Entry {
        get {
            external js { console.log('get'); }
            return target
        }
    }
}
class Main {
    static rhs() -> Int { external js { console.log('rhs'); } return 42 }
    static before() { external js { console.log('before'); } }
    public static main() {
        let entry = Entry()
        let root = Root(entry)
        before()
        root["--target"].value = rhs()
        let result = entry.value
        external js { console.log(#{result}); }
    }
}
'''


class IndexedMemberWriteTests(unittest.TestCase):
    def compile_source(self, tmp, source):
        src = Path(tmp) / 'Main.flat'
        src.write_text(source)
        out = Path(tmp) / 'main.js'
        result = subprocess.run(['node', COMPILER, src, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                cwd=tmp, capture_output=True, text=True, timeout=120)
        return result, out

    def test_write_through_string_indexer(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, out = self.compile_source(tmp, SOURCE)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                             'before\nget\nrhs\n42\n')

    def test_reject_invalid_writes_without_artifact(self):
        for replacement, message in [('value = true', 'Member assignment type mismatch'),
                                     ('value =;', 'Member assignment requires a value'), ('value', 'syntax')]:
            with self.subTest(replacement=replacement), tempfile.TemporaryDirectory() as tmp:
                result, out = self.compile_source(tmp, SOURCE.replace('value = rhs()', replacement))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stdout + result.stderr)
                self.assertFalse(out.exists())
