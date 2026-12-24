"""Compile the writer's actual nullable constructor selector with declared String.plus."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / 'Flat-Compiler/dist/es6/index.js'
WRITER = ROOT / 'Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6CallEmitter.flat'
STRING = '''package flat
import flat/operators/PlusOperator
class String implements PlusOperator<String, String> {
    visible native String text
    public construct(native String value) { this.text = value }
    public plus(String other) -> String {
        native var String result
        external { #{result} = #{text} + #{other.text}; }
        return String(result)
    }
}
'''
MAIN = '''package flat
class Main {
METHOD
    public static main() {
        let e = Main()
        let named = e.emitConstructorCall("Box", "x", "create")
        let plain = e.emitConstructorCall("Box", "y")
        external { console.log(#{named.text}, #{plain.text}); }
    }
}
'''


class ConstructorText(unittest.TestCase):
    def check(self, body=None, selection=False, expected=None):
        method = '    public emitConstructorCall(' + WRITER.read_text().split('    public emitConstructorCall(')[1].split('\n    }', 1)[0] + '\n    }'
        if selection:
            writer = WRITER.with_name('Es6ExpressionOrchestrator.flat').read_text()
            selector = writer.split('                : null\n            var String selected = owner', 1)[1].split('return emitSelectedConstructor', 1)[0]
            method = method.split('    ) -> String {')[0] + '''    ) -> String {
        let owner = ownerName
        var String selected = owner''' + selector + 'return selected\n    }'
        if body:
            method = method.split('    ) -> String {')[0] + '    ) -> String {\n' + body + '\n    }'
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, source in [('Main', MAIN.replace('METHOD', method)), ('String', STRING),
                                 ('PlusOperator', 'package flat/operators\ntrait PlusOperator<In, Out> { public plus(In other) -> Out }')]:
                path = Path(tmp, name + '.flat')
                path.write_text(source)
                files.append(path)
            for order in (files, files[::-1]):
                with self.subTest(first=order[0].name, body=body):
                    out = order[0].with_suffix('.js')
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = (result.stdout + result.stderr)[-1000:]
                    self.assertEqual(result.returncode, 0, log)
                    output = expected or ('Box.create Box\n' if selection else 'Box.create(x) new Box(y)\n')
                    self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10), output)

    def test_selected_constructor(self):
        self.check(selection=True)

    def test_writer(self):
        self.check()

    def test_nullable_operand(self):
        self.check('return ownerName + constructorName', expected='Boxcreate Boxnull\n')
        self.check('if (!constructorName) { return ownerName + constructorName; } return ownerName', expected='Box Boxnull\n')
