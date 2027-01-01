"""An earlier consumer must see the producer's inferred canonical String."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package flat
class Instance { public construct(visible Owner declarationType) {} }
class Main {
    public static matchesOwner(Instance item, String expected) -> Bool {
        if (let current = item.declarationType) {
            return item.declarationType.value() == expected && true
        }
        return false
    }
    public static main() {
        let item = Instance(Owner(Identity(1)))
        let yes = matchesOwner(item, "class:1")
        let no = matchesOwner(item, "class:2")
        external js { console.log(#{yes}, #{no}); }
    }
}
'''
OWNER = '''package flat
class Identity { public construct(visible Int value) {} }
abstract class Base { public abstract value() -> String }
class Owner extends Base {
    public construct(visible Identity identity) {}
    override public value() => "class:#{identity.value}"
}
'''
STRING = '''package flat
class String {
    visible native String data
    public construct(native String text) { data = text }
    public equals(String other) -> Bool => data == other.data
}
'''


class InferredInterpolationTests(unittest.TestCase):
    def check_owner(self, owner, invalid=False):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, source in [('Main', MAIN), ('Owner', owner), ('String', STRING)]:
                path = Path(tmp) / f'{name}.flat'
                path.write_text(source)
                files.append(path)
            for i, inputs in enumerate((files, files[::-1])):
                with self.subTest(first=inputs[0].name):
                    before = set(Path(tmp).iterdir())
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if invalid:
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
                        self.assertEqual(record['code'], 'binding.unresolved-reference')
                        self.assertEqual(record['message'], "Unknown local 'missing'")
                        self.assertEqual(Path(record['source']).resolve(), files[1].resolve())
                        self.assertEqual(record['range'], dict(
                            startLine=6, startColumn=41, endLine=6, endColumn=48,
                            startTokenIndex=47, endTokenIndex=48))
                    else:
                        self.assertEqual(result.returncode, 0, log[-1200:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true false\n')

    def test_inferred_and_explicit(self):
        self.check_owner(OWNER.replace('value() =>', 'value() -> String =>'))
        self.check_owner(OWNER)

    def test_invalid_interpolation_still_checks_the_body(self):
        self.check_owner(OWNER.replace('identity.value', 'missing'), invalid=True)


if __name__ == '__main__':
    unittest.main()
