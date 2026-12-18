"""Check evaluation and storage at a reached else-if assignment."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Item { public construct(visible Int code) {} }
class Picker {
    var Item? writer
    find(Item? candidate) -> Item? {
        external js { console.log('find'); }
        return candidate
    }
    public choose(Bool skip, Item? candidate) {
        if (skip) { external js { console.log('skip'); } }
        else if (writer = find(candidate)) { external js { console.log('hit'); } }
        else { external js { console.log('miss'); } }
        let stored = writer
        external js { console.log(#{stored} === #{candidate}); }
    }
}
class Main {
    public static main() {
        let picker = Picker()
        let item = Item(7)
        picker.choose(false, item)
        picker.choose(true, item)
        picker.choose(false, null)
        var Bool ready = true
        if (ready = false) { external js { throw Error('wrong branch'); } }
        external js { console.log(#{ready}); }
    }
}
'''


class IfStoreTests(unittest.TestCase):
    def compile_source(self, source, output):
        path = output.with_suffix('.flat')
        path.write_text(source)
        return subprocess.run(['node', CLI, path, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=60)

    def test_store_once_only_on_reached_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'Main.js'
            result = self.compile_source(SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            run = subprocess.run(['node', output], cwd=tmp, check=True, capture_output=True, text=True, timeout=10)
            self.assertEqual(run.stdout.splitlines(), ['find', 'hit', 'true', 'skip', 'true', 'find', 'miss', 'true', 'false'])

    def test_bad_store_does_not_emit(self):
        for before, after, diagnostic in [
            ('var Item?', 'Item?', 'mutable'),
            ('var Bool ready', 'let ready', 'mutable'),
            ('writer = find(candidate)', 'writer = 1', 'Field assignment type mismatch'),
            ('ready = false', 'ready = ', 'Expected assignment value'),
        ]:
            with self.subTest(after=after), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(SOURCE.replace(before, after), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())
