"""Foreach captures the collection before invalidating facts for repeated reads."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_structured_returns as returns

MODEL = '''package probe
class Items {
    visible Int count => 7
    visible Items iterator => this
    visible Bool hasNext => true
    visible Int stepNext => 7
}
'''
MAIN = '''package probe
class Main {
    public Int result = 0
    public construct(Items? values) {
        if (values) { for (item in values) { result = item; break; } }
    }
    public read(Items? values) {
        if (values != null) { for (item in values) { result += item; break; } }
    }
    public static main() {
        let a = Main(Items())
        let b = Main(null)
        a.read(Items())
        b.read(null)
        let x = a.result
        let y = b.result
        external js { console.log(#{x}, #{y}); }
    }
}
'''


class ForeachEntry(unittest.TestCase):
    def test_constructor_and_method(self):
        returns.StructuredReturns.check(self, MAIN, dict(Model=MODEL), '14 0\n')

    def test_missing_or_invalidated_guard(self):
        for prefix in ['', 'var Items? current = values; if (current) { current = null; LOOP }']:
            loop = 'for (item in values) { result = item; break; }'
            body = prefix.replace('LOOP', loop.replace('in values', 'in current')) or loop
            source = MAIN.replace('if (values) { ' + loop + ' }', body)
            with tempfile.TemporaryDirectory() as tmp:
                main, model = Path(tmp, 'Main.flat'), Path(tmp, 'Model.flat')
                main.write_text(source)
                model.write_text(MODEL)
                for order in [(main, model), (model, main)]:
                    with self.subTest(body=body, first=order[0].name):
                        output = Path(tmp, 'out.js')
                        result = subprocess.run(['node', returns.CLI, *order, '-target', 'es6',
                                                 '-main', 'probe/Main', '-o', output], cwd=tmp,
                                                capture_output=True, text=True, timeout=60)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(output.exists())
                        self.assertIn("Iterator protocol requires one 'iterator' property on 'nullable:",
                                      result.stdout + result.stderr)
