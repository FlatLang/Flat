"""Only proven reference upcasts can share an applied trait getter slot."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_inherited_property import CLI

MODEL = '''package probe
trait Cursor<T> { visible T next }
trait Source<T> { visible Cursor<T> iterator }
class Concrete<T> implements Cursor<T> {
    public construct(visible T item) {}
    visible T next => item
}
'''
MAIN = '''package probe
class Items<A,B> implements Source<B> {
    public construct(visible Concrete<B> stored) {}
    override visible Concrete<B> iterator => stored
}
class Main {
    public static read(Source<Int> source) -> Int { return source.iterator.next }
    public static main() {
        let result = read(Items<Bool,Int>(Concrete<Int>(42)))
        external { console.log(#{result}); }
    }
}
'''


class TraitResult(unittest.TestCase):
    def test_forwarded_default(self):
        model = '''package probe
trait Source<T> {
    public filter(test(T item) -> Bool) -> Source<T> { return this }
    public filterNull() => filter({ _ != null })
    visible Int count => 1
}
class Numbers implements Source<Int> {}
'''
        main = '''package probe
class Items<E> implements Source<E> {
    override public filterNull() => this
    override visible Int count => 42
}
class Main {
    public static read(Source<Bool> source) -> Int { return source.filterNull().count }
    public static main() {
        let result = read(Items<Bool>())
        external { console.log(#{result}); }
    }
}
'''
        self.check(model, main, 'forwarded')
        self.check(model, main.replace('filterNull() => this', 'filterNull() -> Numbers { return Numbers() }'), 'specialized')

    def test_iterator(self):
        for variant in ('valid', 'wrong-slot', 'unrelated', 'nullable'):
            model = MODEL.replace(' implements Cursor<T>', '') if variant == 'unrelated' else MODEL
            source = MAIN
            if variant == 'wrong-slot':
                source = source.replace('implements Source<B>', 'implements Source<A>')
            if variant == 'nullable':
                source = source.replace('Concrete<B> iterator', 'Concrete<B>? iterator')
            self.check(model, source, variant)

    def check(self, types, source, variant):
        with tempfile.TemporaryDirectory() as tmp:
            model, main = Path(tmp, 'Model.flat'), Path(tmp, 'Main.flat')
            model.write_text(types)
            main.write_text(source)
            for first, second in ((main, model), (model, main)):
                with self.subTest(variant=variant, first=first.name):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', CLI, first, second, '-target', 'es6', '-main', 'probe/Main', '-o', out], cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = (run.stdout + run.stderr)[-900:]
                    if variant in ('valid', 'forwarded'):
                        self.assertEqual(run.returncode, 0, log)
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), '42\n')
                    else:
                        self.assertNotEqual(run.returncode, 0)
                        name = 'filterNull' if variant == 'specialized' else 'iterator'
                        self.assertIn(f"Invalid interface result for '{name}'", log)
                        self.assertFalse(out.exists())
