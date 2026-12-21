"""A constructor-body parent call is a delegation edge, not a free function."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
PARENT = '''package probe
class Parent {
    public construct(visible Int n, visible Int extra = 4) {
        external js { console.log('parent'); }
    }
}
'''
MAIN = '''package probe
class Child extends Parent {
    visible Int value
    public construct(Int input) {
        super(input)
        this.value = input
        external js { console.log('child'); }
    }
}
class Main {
    public static main() {
        let c = Child(7)
        let n = c.n
        let extra = c.extra
        let value = c.value
        external js { console.log(#{n}, #{extra}, #{value}); }
    }
}
'''


class BodySuper(unittest.TestCase):
    def check(self, call, expected=None, error=None, trace="parent\nchild\n", trailing=False):
        with tempfile.TemporaryDirectory() as tmp:
            child, parent = Path(tmp) / 'Main.flat', Path(tmp) / 'Parent.flat'
            source = MAIN
            if trailing:
                source = source.replace('super(input)', '').replace("console.log('child'); }",
                                 "console.log('child'); }\n        super(input)")
            child.write_text(source.replace('super(input)', call))
            parent.write_text(PARENT)
            for first, second in [(child, parent), (parent, child)]:
                with self.subTest(call=call, first=first.name):
                    out = first.with_suffix('.js')
                    result = subprocess.run(['node', CLI, first, second, '-target', 'es6',
                                             '-main', 'probe/Main', '-o', out], cwd=tmp,
                                            capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(error, log[-1400:])
                        self.assertFalse(out.exists())
                    else:
                        self.assertEqual(result.returncode, 0, log[-950:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True,
                                         timeout=10), trace + expected + '\n')

    def test_parent_runs_once_before_child(self):
        self.check('super(input)', '7 4 7')
        self.check('super((input), extra: 9);', '7 9 7')

    def test_split_and_trailing_parent(self):
        self.check("external js { console.log('pre'); }\n        super(input)",
                   '7 4 7', trace='pre\nparent\nchild\n')
        self.check("super(input)", '7 4 7', trace='child\nparent\n', trailing=True)

    def test_invalid_edges(self):
        self.check('super(false)', error="No overload of 'Parent'")
        self.check('super(bad: input)', error="No overload of 'Parent'")
        self.check('super(input); super(input)', error='Duplicate parent call')
        self.check('this.value = input; super(input)', error='binding.constructor-before-base: Constructor setup cannot use the uninitialized receiver')
        self.check('super(input); this(input)', error='cannot combine')
