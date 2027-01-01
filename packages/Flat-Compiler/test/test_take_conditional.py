"""Nullable observations must not silently narrow in an inherited getter."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
ITERATOR = '''package probe
trait Iterator<E> {
    visible E stepNext
    visible E? next => null
}
'''
STREAM = '''package probe
class StreamIterator<E> implements Iterator<E> {
    public construct(visible Iterator<E> iterator) {}
    override visible E stepNext => iterator.stepNext
    override visible E? next => null
}
'''
TAKE = '''package probe
class TakeIterator<Type> extends StreamIterator<Type> {{
    public construct(Iterator<Type> iterator, private Bool ready) => super(iterator) {{}}
    override visible Type stepNext => iterator.stepNext
    override visible Type next => ready ? {arms}
}}
'''
MAIN = 'package probe\nclass Main { public static main() {} }\n'


class TakeConditional(unittest.TestCase):
    def test_nullable_observation(self):
        # The other arm is required so only the nullable inherited read can fail.
        for arms, column, token in [('iterator.next : iterator.stepNext', 43, 48),
                                    ('iterator.stepNext : iterator.next', 63, 52)]:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                take = root / 'TakeIterator.flat'
                files = [root / 'Main.flat', root / 'Iterator.flat', root / 'StreamIterator.flat', take]
                for path, text in zip(files, (MAIN, ITERATOR, STREAM, TAKE.format(arms=arms))):
                    path.write_text(text)
                target = f'generic-parameter:{take}@compiler-input:class:2:declaration:class:TakeIterator:0:Type'
                for order in (files, files[::-1]):
                    with self.subTest(arms=arms, first=order[0].name):
                        out = root / 'program.js'
                        result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main',
                                                 'probe/Main', '-o', out], cwd=root, text=True,
                                                capture_output=True, timeout=90)
                        self.assertEqual(result.returncode, 1, result.stderr)
                        self.assertEqual(set(root.iterdir()), set(files))
                        report, = (json.loads(line) for line in result.stdout.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertIs(report['complete'], True, report)
                        self.assertIs(report['cleanupSettled'], True)
                        self.assertIs(report['cancelled'], False)
                        self.assertEqual(report['diagnosticCount'], 1)
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.conditional-context')
                        self.assertEqual(record['source'], str(take))
                        self.assertEqual(record['message'],
                                         f"Conditional branch cannot implicitly convert 'nullable:{target}' to '{target}'")
                        self.assertEqual(record['range'], dict(startLine=5, endLine=5, startColumn=column,
                                                               endColumn=column + len('iterator.next'),
                                                               startTokenIndex=token, endTokenIndex=token + 3))

    def test_nullable_results_preserve_falsy_values(self):
        source = '''package probe
class Main {
    public static number(Bool pick, Int? value) -> Int? => pick ? value : null
    public static flag(Bool pick, Bool? value) -> Bool? => pick ? null : value
    public static main() {
        let zero = number(true, 0)
        let no = flag(false, false)
        let absent = number(false, 0)
        let missing = flag(true, false)
        external js { console.log(#{zero} === 0, #{no} === false, #{absent} === null, #{missing} === null); }
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            main.write_text(source)
            out = main.with_suffix('.js')
            result = subprocess.run(['node', CLI, main, '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                    cwd=tmp, text=True, capture_output=True, timeout=90)
            self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1000:])
            self.assertEqual(subprocess.check_output(['node', out], cwd=tmp, text=True, timeout=10),
                             'true true true true\n')
