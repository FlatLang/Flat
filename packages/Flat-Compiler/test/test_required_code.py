"""A successful result supplies non-null text; a diagnostic is not empty code."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, STRING, WRITER

MAIN = '''package flat
class Result {
    public construct(visible String? code = null) {}
METHOD
}
class Main {
    public static append(String prefix, Result result) -> String { return prefix + ACCESS; }
    public static main() {
        let joined = append("a", Result("b"))
        external { console.log(#{joined.text}); }
    }
}
'''


class RequiredCode(unittest.TestCase):
    def test_checked_text(self):
        result = WRITER.with_name('Es6CodeResult.flat').read_text()
        method = result.partition('    public requireCode(')[2]
        if method:
            method = '    public requireCode(' + method.split('\n    }')[0] + '\n    }'
        plan = WRITER.with_name('Es6ConstructorPlanEmitter.flat').read_text()
        access = plan.split(' + name + " = " + ', 1)[1].split(' + ', 1)[0].replace('value.', 'result.')
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, source in [('Main', ''), ('String', STRING), ('PlusOperator',
                    'package flat/operators\ntrait PlusOperator<In, Out> { public plus(In other) -> Out }'),
                    ('Exception', 'package flat\nclass Exception { public construct(String reason) {} }')]:
                path = Path(tmp, name + '.flat')
                path.write_text(source)
                files.append(path)
            for index, operand in enumerate((access, 'result.code')):
                files[0].write_text(MAIN.replace('METHOD', method).replace('ACCESS', operand))
                for order in (files, files[::-1]):
                    with self.subTest(first=order[0].name, index=index):
                        out = Path(tmp, str(index) + order[0].stem + '.js')
                        result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (result.stdout + result.stderr)[-1000:]
                        if index:
                            self.assertNotEqual(result.returncode, 0)
                            self.assertFalse(out.exists())
                            self.assertIn('String addition requires a declared text conversion contract', log)
                        else:
                            self.assertEqual(result.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10), 'ab\n')
