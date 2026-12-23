"""Declared class names resolve in lexical scope before ES6 emission."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
MAIN = '''package probe
class Main {
    public static main() {
        let name = AnnotationParser.class.name
        external js { console.log(#{name}); }
    }
}
'''


class DeclaredClassName(unittest.TestCase):
    def test_visible_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp, 'Main.flat')
            parser = Path(tmp, 'AnnotationParser.flat')
            parser.write_text('package probe\nclass AnnotationParser {}\n')
            for case, name in enumerate(('AnnotationParser', 'Missing', 'annotationParser')):
                main.write_text(MAIN.replace('AnnotationParser', name))
                for i, order in enumerate(((main, parser), (parser, main))):
                    with self.subTest(name=name, first=order[0].name):
                        out = Path(tmp, f'{case}-{i}.js')
                        result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'probe/Main',
                                                 '-o', out], cwd=tmp, text=True, capture_output=True, timeout=60)
                        log = result.stdout + result.stderr
                        if name == 'AnnotationParser':
                            self.assertEqual(result.returncode, 0, log[-800:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                             'AnnotationParser\n')
                            continue
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(out.exists())
                        report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                        self.assertTrue(report['complete'])
                        record, = report['records']
                        self.assertEqual(record['code'], 'binding.unresolved-reference')
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        self.assertEqual(record['range'], dict(startLine=4, endLine=4, startColumn=20,
                                                              endColumn=20 + len(name), startTokenIndex=14,
                                                              endTokenIndex=15))
