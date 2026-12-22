"""Non-null collections accept guarded additions, not nullable placeholders."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ARRAY = '''package flat/datastruct/list
class Array<E> {
    visible var Int count
    public construct() {}
    public construct(native_array E[] data, Int n) { count = n }
    public add(E item) { count++ }
    public addAll(E[] items) { count = items.count }
}
'''
MAIN = '''package flat/datastruct/list
class Main {
    public static run(Main value, Bool show) -> Int {
        let types = Array<Main>()
        if (show) types.add(value)
        return types.count
    }
    public static main() {
        let a = run(Main(), true)
        let b = run(Main(), false)
        external js { console.log(#{a}, #{b}); }
    }
}
'''


class ConditionalElements(unittest.TestCase):
    def check(self, main=MAIN, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            src, ext = Path(tmp) / 'Main.flat', Path(tmp) / 'Array.flat'
            src.write_text(main)
            ext.write_text(ARRAY)
            for i, order in enumerate(((src, ext), (ext, src))):
                with self.subTest(first=order[0].name):
                    out = Path(tmp) / f'out{i}.js'
                    result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                             'flat/datastruct/list/Main', '-o', out], cwd=tmp, text=True,
                                            capture_output=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-900:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         '1 0\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    report, = (json.loads(row) for row in log.splitlines()
                               if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'], report)
                    self.assertEqual(report['diagnosticCount'], 1)
                    record, = report['records']
                    self.assertEqual(Path(record['source']).resolve(), src.resolve())
                    code, message, first, column, start, end = error
                    self.assertEqual(record['code'], code)
                    self.assertIn(message, record['message'])
                    self.assertEqual(record['range'], dict(startLine=5, endLine=5, startColumn=first,
                                                           endColumn=column, startTokenIndex=start, endTokenIndex=end))

    def test_guarded(self):
        self.check()
        self.check(MAIN.replace('types.add(value)', 'types.addAll([value])'))

    def test_strict_elements(self):
        # addAll expects Main[], so a bad literal element fails before overload selection.
        for element, kind, column, end in [('show ? value : null', 'nullable:class:', 42, 41),
                                           ('true', 'primitive:Bool', 27, 37)]:
            with self.subTest(element=element):
                self.check(MAIN.replace('if (show) types.add(value)', f'types.addAll([{element}])'),
                           ('type.array-element-conversion', f"Array element '{kind}", 23, column, 36, end))
        self.check(MAIN.replace('if (show) types.add(value)', 'types.addAll(value)'),
                   ('type.call-no-match', "'addAll'", 9, 14, 31, 32))
