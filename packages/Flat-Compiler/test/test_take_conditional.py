"""Nullable observations must not silently narrow in an inherited getter."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_inherited_property import CLI


class TakeConditional(unittest.TestCase):
    def test_nullable_observation(self):
        packages = Path(__file__).resolve().parents[2]
        core = packages / 'Flat-Core/src/flat/datastruct/list'
        stream = packages / 'Stream/src/flat/stream'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            main = root / 'Main.flat'
            main.write_text('package flat/stream\nclass Main { public static main() {} }\n')
            base = root / 'Exception.flat'
            base.write_text('package flat/exception\nclass Exception { public construct(String message) {} }\n')
            iterator = root / 'Iterator.flat'
            parent = root / 'StreamIterator.flat'
            for path, origin in [(iterator, core), (parent, stream)]:
                text = (origin / path.name).read_text()
                path.write_text(text.replace(' current =>', '? current =>').replace(' next =>', '? next =>'))
            take = root / 'TakeIterator.flat'
            # Isolate next from the separate, non-conditional current getter.
            take.write_text((stream / take.name).read_text().replace('Type current =>', 'Type? current =>'))
            files = [main, iterator, core / 'NoSuchElementException.flat', parent, take, base]
            for order in (files, files[::-1]):
                with self.subTest(first=order[0].name):
                    out = order[0].with_suffix('.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'flat/stream/Main', '-o', out], cwd=root, text=True,
                                            capture_output=True, timeout=90)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertFalse(list(root.glob(out.name + '*')))
                    report, = (json.loads(line) for line in result.stdout.splitlines()
                               if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    self.assertTrue(report['cleanupSettled'])
                    self.assertFalse(report['cancelled'])
                    self.assertEqual(report['diagnosticCount'], 1)
                    record, = report['records']
                    self.assertEqual(record['code'], 'type.conditional-context')
                    self.assertEqual(record['source'], str(take))
                    self.assertEqual(record['range'], dict(startLine=13, endLine=13, startColumn=54,
                                                           endColumn=67, startTokenIndex=77, endTokenIndex=80))

    def test_nullable_results_preserve_falsy_values(self):
        source = '''package probe
class Main {
    public static number(Bool pick, Int? value) -> Int? => pick ? value : null
    public static flag(Bool pick, Bool? value) -> Bool? => pick ? null : value
    public static main() {
        let zero = number(true, 0)
        let no = flag(false, false)
        let absent = number(false, 0)
        let missing = flag(true, false)
        external js { console.log(#{zero} === 0, #{no} === false, #{absent} === null, #{missing} === null); }
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            main.write_text(source)
            out = main.with_suffix('.js')
            result = subprocess.run(['node', CLI, main, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                    cwd=tmp, text=True, capture_output=True, timeout=90)
            self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1000:])
            self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10),
                             'true true true true\n')
