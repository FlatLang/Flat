"""Runtime class tokens must be selected per receiver, not per generic owner."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
SOURCE = '''package probe
class Class {}
class Node {}
class Leaf extends Node {}
class Other {}
class Pattern<reified T extends Node> {
    public getNodeType() => T.class
}
class Main {
    public static main() {
        let first = Pattern<Leaf>()
        let second = Pattern<Node>()
        let a = first.getNodeType()
        let b = second.getNodeType()
        let c = Leaf.class
        let d = Node.class
        external js { console.log(#{a} === #{c}, #{b} === #{d}, #{a} !== #{b}); }
    }
}
'''


class ReifiedParameter(unittest.TestCase):
    def check(self, source, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Main.flat'
            out = src.with_suffix('.js')
            src.write_text(source)
            result = subprocess.run(['node', CLI, src, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                    cwd=tmp, capture_output=True, text=True, timeout=60)
            log = (result.stdout + result.stderr)[-1000:]
            if error:
                self.assertNotEqual(result.returncode, 0, log)
                self.assertIn(error, log)
                self.assertFalse(out.exists())
            else:
                self.assertEqual(result.returncode, 0, log)
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true true true\n')

    def test_distinct_runtime_identity(self):
        self.check(SOURCE)

    def test_selected_constructor_reads_metadata(self):
        source = SOURCE.replace('    public getNodeType() => T.class', '''    visible Class captured
    public construct(Int value) { captured = T.class }
    public construct(Bool flag) { captured = T.class }
    public getNodeType() => captured''')
        self.check(source.replace('Pattern<Leaf>()', 'Pattern<Leaf>(1)').replace('Pattern<Node>()', 'Pattern<Node>(true)'))

    def test_inherited(self):
        source = SOURCE.replace('class Main', '''class Concrete extends Pattern<Leaf> {}
class Derived<reified U extends Node> extends Pattern<U> {}
class Main''')
        self.check(source.replace('Pattern<Leaf>()', 'Concrete()').replace('Pattern<Node>()', 'Derived<Node>()'))

    def test_forwarded(self):
        source = SOURCE.replace('class Main', '''class Factory<reified U extends Node> {
    public create() -> Pattern<U> { return Pattern<U>() }
}
class Main''')
        self.check(source.replace('Pattern<Leaf>()', 'Factory<Leaf>().create()')
                   .replace('Pattern<Node>()', 'Factory<Node>().create()'))

    def test_unavailable(self):
        for declaration in ['class Raw extends Pattern {}',
                            'class Erased<U extends Node> extends Pattern<U> {}',
                            'class Static<reified U extends Node> { public static make() => Pattern<U>() }']:
            with self.subTest(declaration=declaration):
                self.check(SOURCE.replace('class Main', declaration + '\nclass Main'), 'reified')

    def test_invalid(self):
        for old, new, error in [('reified T', 'T', 'reified'), ('extends Node>', 'extends >', 'Invalid Flat top-level type header'),
                                ('Pattern<Leaf>', 'Pattern<Other>', 'bound'),
                                ('public getNodeType', 'public static getNodeType', 'instance')]:
            with self.subTest(new=new):
                self.check(SOURCE.replace(old, new), error)
