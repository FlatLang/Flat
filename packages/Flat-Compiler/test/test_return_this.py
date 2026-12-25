"""Receiver results must preserve instance identity and reject static methods."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI

MODEL = '''package probe
class Chain<T> {
    public construct(visible T value) {}
    public step() -> this { let seen = 1 }
}
'''
MAIN = '''package probe
class Main { public static main() {
    let original = Chain<Int>(42)
    let result = original.step()
    external { console.log(#{result} === #{original}, #{result.value}); }
} }
'''


class ReturnThis(unittest.TestCase):
    def test_identity(self):
        self.check(MODEL, MAIN)

    def test_static(self):
        for body in ('let seen = 1', ''):
            self.check(MODEL.replace('public step', 'public static step').replace('let seen = 1', body),
                       'package probe\nclass Main { public static main() {} }', reject=True)

    def check(self, source, client, reject=False):
        with tempfile.TemporaryDirectory() as tmp:
            main, chain = Path(tmp, 'Main.flat'), Path(tmp, 'Chain.flat')
            main.write_text(client)
            chain.write_text(source)
            for files in ((main, chain), (chain, main)):
                with self.subTest(first=files[0].name, source=source):
                    out = files[0].with_suffix('.js')
                    run = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                         cwd=tmp, text=True, capture_output=True, timeout=90)
                    log = run.stdout + run.stderr
                    if reject:
                        self.assertNotEqual(run.returncode, 0)
                        self.assertFalse(out.exists())
                        self.assertNotIn('TypeError:', log)
                        report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                        self.assertTrue(report["complete"] and report["cleanupSettled"], report)
                        self.assertEqual(report["diagnosticCount"], 1)
                        record, = report['records']
                        self.assertEqual(record['code'], 'binding.missing-receiver')
                        self.assertIn('requires an instance receiver', record['message'])
                        self.assertEqual(Path(record['source']).resolve(), chain.resolve())
                        self.assertEqual(record['range']['startLine'], 4)
                    else:
                        self.assertEqual(run.returncode, 0, log[-800:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true 42\n')
