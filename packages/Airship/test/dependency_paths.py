"""Run the dependency path map through a built Flat compiler."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

AIRSHIP = Path(__file__).resolve().parents[1]
CLI = AIRSHIP.parent / 'Flat-Compiler/dist/es6/index.js'
SERVICE = AIRSHIP / 'src/flat/airship/services/DependencyService.flat'
MAIN = '''package probe
import flat/datastruct/list/Array
class Main {
    public static get(String baseLocation, String[] paths) -> String[] {
        BODY
    }
    public static main() {
        let paths = get("base", Array<String>("main", "tests"))
        let a = paths.first.data
        let b = paths.second.data
        external { console.log(#{a}, #{b}); }
    }
}
'''
SUPPORT = {
    'Array': '''package flat/datastruct/list
class Array<E> {
    public construct(visible E first, visible E second) {}
    public map<Out>(mapFunc(E x, Int i, Array<E> array) -> Out) -> Out[] {
        return Array<Out>(mapFunc(first, 0, this), mapFunc(second, 1, this))
    }
}
''',
    'String': '''package flat
import flat/operators/PlusOperator
class String implements PlusOperator<String, String> {
    visible native String data
    public construct(native String value) { data = value }
    public plus(String other) -> String { native var String joined; external { #{joined} = #{data} + #{other.data}; } return String(joined) }
}
''',
    'Plus': '''package flat/operators
trait PlusOperator<In, Out> { public plus(In other) -> Out }
''',
}


class DependencyPaths(unittest.TestCase):
    def test_map_result(self):
        actual = next(line.strip() for line in SERVICE.read_text().splitlines() if 'return paths.map' in line)
        cases = [
            (actual, None),
            ('return paths.map<String>({ baseLocation.data })', ('type.call-no-match', "No overload of 'map'", 5, 56, 31, 44)),
            ('return paths.map<String>({ true })', ('type.call-no-match', "No overload of 'map'", 5, 43, 31, 42)),
            ('let result = paths.map({ baseLocation.data })\n        return result',
             ('type.return', 'Array<builtin:String>', 6, 22, 44, 45)),
        ]
        for body, error in cases:
            for reverse in (False, True):
                with self.subTest(body=body, reverse=reverse), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    main = root / 'Main.flat'
                    main.write_text(MAIN.replace('BODY', body))
                    files = [main]
                    for name, source in SUPPORT.items():
                        files.append(root / (name + '.flat'))
                        files[-1].write_text(source)
                    if reverse:
                        files.reverse()
                    out = root / 'out.js'
                    result = subprocess.run(['node', CLI, *files, '-target', 'es6', '-main', 'probe/Main',
                                             '-o', out], cwd=root, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if not error:
                        self.assertEqual(result.returncode, 0, log[-800:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                         'base/main base/tests\n')
                        continue
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(out.exists())
                    self.assertFalse(Path(str(out) + '.flat-incremental.json.lock').exists())
                    report = next(json.loads(row) for row in log.splitlines()
                                  if row.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    self.assertTrue(report['complete'] and report['cleanupSettled'])
                    record, = report['records']
                    code, message, line, end, first, last = error
                    self.assertEqual(record['code'], code)
                    self.assertIn(message, record['message'])
                    self.assertEqual(Path(record['source']).resolve(), main.resolve())
                    self.assertEqual(record['range'], dict(startLine=line, startColumn=16, endLine=line,
                                                           endColumn=end, startTokenIndex=first, endTokenIndex=last))


if __name__ == '__main__':
    unittest.main()
