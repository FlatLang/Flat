"""Run indexed call through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SOURCE = '''package probe
class Bucket {
    public addAll(Int value) { external js { console.log(#{value}); } }
}
class Main {
    static index() -> Int { external js { console.log('index'); } return 0 }
    public static main() {
        let incoming = [Bucket()]
        incoming[index()].addAll(42)
        external js { console.log('done'); }
    }
}
'''


CHAIN = '''package probe
class Gate {
    public construct(visible Bucket release, visible Bucket settled) {}
}
class Bucket {
    public complete(Bool ready) { external js { console.log('complete', #{ready}); } }
    public get() { external js { console.log('get'); } }
}
class Provider {
    public construct(visible Gate[] gates) {}
}
class Main {
    static index(Int i) -> Int { external js { console.log('index', #{i}); } return i }
    public static main() {
        let provider = Provider([Gate(Bucket(), Bucket())])
        var i = 1
        i--
        provider.gates[index(i)].release.complete(true)
        provider.gates[i].settled.get()
    }
}
'''


class IndexedCallTests(unittest.TestCase):
    def test_member_chain_after_decrement(self):
        for suffix in ['.release.complete(true)', '.release']:
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / 'Main.flat'
                src.write_text(CHAIN.replace('.release.complete(true)', suffix))
                out = Path(tmp) / 'main.js'
                result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                         '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                        text=True, timeout=120)
                if suffix == '.release':
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('invalid-statement-syntax', result.stdout + result.stderr)
                    self.assertFalse(out.exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                     'index 0\ncomplete true\nget\n')

    def test_indexed_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            src.write_text(SOURCE)
            out = Path(tmp) / 'main.js'
            result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', src, '-target', 'es6',
                                     '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'index\n42\ndone\n')


if __name__ == '__main__':
    unittest.main()
