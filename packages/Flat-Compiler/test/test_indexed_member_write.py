"""Indexed receiver writes at newline boundaries, through public flatc and Node."""
import json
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

    def test_inline_indexed_assignment_continuation(self):
        source = '''package probe
class Main {
    static rhs() -> Int { external js { console.log('rhs'); } return 42 }
    static write(Bool ready) -> Int {
        let items = [7]
        var i = 0
        if (ready) items[i] =
            rhs()
        i++
        return items[0] + i
    }
    public static main() {
        let skipped = write(false)
        let written = write(true)
        external js { console.log(#{skipped}, #{written}); }
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            result, out = self.compile_source(tmp, source)
            self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1000:])
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'rhs\n8 43\n')

    def test_missing_indexed_value_reports_assignment_operator(self):
        for ending in (';', '\n'):
            with self.subTest(ending=ending), tempfile.TemporaryDirectory() as tmp:
                line = '    if (true) items[0] ='
                source = 'package probe\nclass Main { public static main() {\n' + line + ending + '} }'
                result, out = self.compile_source(tmp, source)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out.exists())
                report = next(json.loads(row) for row in (result.stdout + result.stderr).splitlines()
                              if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                self.assertTrue(report['complete'])
                record, = report['records']
                self.assertEqual(record['code'], 'invalid-statement-syntax')
                self.assertIn('Array assignment requires a value', record['message'])
                span = record['range']
                self.assertEqual((span['startLine'], span['startColumn'], span['endColumn']),
                                 (3, len(line), len(line) + 1))
                self.assertEqual(span['endTokenIndex'], span['startTokenIndex'] + 1)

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
