"""Implicit callback callees consume their slot before their arguments."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
BAG = '''package probe
class Bag<T> {
    public construct(visible T item) {}
    public forEach(func(T x, Int i, Bag<T> list)) { func(item, 7, this) }
}
'''
MAIN = '''package probe
class Main {
    static fire(action()) { let bag = Bag<action()>(action); bag.forEach({ _() }); }
    static send(action(Int n)) { let bag = Bag<action(Int)>(action); bag.forEach({ _(_) }); }
    public static main() {
        fire({ external js { console.log('called'); } })
        send((Int n) => { external js { console.log(#{n}); } })
    }
}
'''


class ImplicitCallee(unittest.TestCase):
    def probe(self, source, reject=False):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / name for name in ('Main.flat', 'Bag.flat')]
            files[0].write_text(source)
            files[1].write_text(BAG)
            for i, inputs in enumerate((files, files[::-1])):
                out = Path(tmp) / f'out{i}.js'
                result = subprocess.run(['node', CLI, *inputs, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = (result.stdout + result.stderr)[-1100:]
                if reject:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertIn("No overload of 'forEach'", log)
                else:
                    self.assertEqual(result.returncode, 0, log)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'called\n7\n')

    def test_implicit_callee(self):
        self.probe(MAIN)

    def test_invalid_invocation(self):
        for call in ('_()', '_(false)', '_(_, _)'):
            with self.subTest(call=call):
                self.probe(MAIN.replace('_(_)', call), True)


if __name__ == '__main__':
    unittest.main()
