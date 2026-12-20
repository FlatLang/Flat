"""An earlier consumer must see the producer's inferred canonical String."""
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
    def check_owner(self, owner, failure=None):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, source in [('Main', MAIN), ('Owner', owner), ('String', STRING)]:
                path = Path(tmp) / f'{name}.flat'
                path.write_text(source)
                files.append(path)
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = result.stdout + result.stderr
                if failure:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(failure, log)
                    self.assertFalse(out.exists())
                else:
                    self.assertEqual(result.returncode, 0, log[-1200:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true false\n')

    def test_inferred_and_explicit(self):
        self.check_owner(OWNER.replace('value() =>', 'value() -> String =>'))
        self.check_owner(OWNER)

    def test_invalid_interpolation_still_checks_the_body(self):
        self.check_owner(OWNER.replace('identity.value', 'missing'), "Unknown interpolation root 'missing'")


if __name__ == '__main__':
    unittest.main()
