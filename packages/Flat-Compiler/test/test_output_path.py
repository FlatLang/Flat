"""Exercise artifact destination selection under declared, effectful String.plus."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_constructor_text import CLI, STRING, WRITER

OUTPUT = WRITER.with_name('Es6ArtifactOutput.flat')
MAIN = '''package flat
class File {
    public construct(visible String normalizedLocation) {}
}
class Main {
    public static choose(String? name, String? folder) -> File {
        let file = name
        let directory = folder
        var File destination
BODY
            destination = File("default")
        }
        return destination
    }
    public static main() {
        let joined = choose("out.js", "dist").normalizedLocation
        let single = choose("out.js", null).normalizedLocation
        external { console.log(#{joined.text}, #{single.text}); }
    }
}
'''


class OutputPath(unittest.TestCase):
    def test_destination(self):
        source = OUTPUT.read_text()
        body = source[source.index('        if (file != null)'):source.index('        } else if (directory != null)')]
        string = STRING.replace('    public plus', '    public contains(String slash) -> Bool { return false }\n    public plus')
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, text in [('Main', ''), ('String', string), ('PlusOperator',
                    'package flat/operators\ntrait PlusOperator<In, Out> { public plus(In other) -> Out }')]:
                path = Path(tmp, name + '.flat')
                path.write_text(text)
                files.append(path)
            for case, fragment in enumerate((body, '        if (true) { destination = File(directory + file)')):
                files[0].write_text(MAIN.replace('BODY', fragment + '        } else {'))
                for order in (files, files[::-1]):
                    with self.subTest(first=order[0].name, case=case):
                        out = Path(tmp, str(case) + order[0].stem + '.js')
                        result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'flat/Main', '-o', out],
                                                cwd=tmp, capture_output=True, text=True, timeout=60)
                        log = (result.stdout + result.stderr)[-1000:]
                        if case:
                            self.assertNotEqual(result.returncode, 0)
                            self.assertFalse(out.exists())
                            self.assertIn("type.binary: Operator '+' is invalid for 'nullable:", log)
                            self.assertIn('Main.flat:10:40', log)
                        else:
                            self.assertEqual(result.returncode, 0, log)
                            self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True,
                                                                     timeout=10), 'dist/out.js out.js\n')
