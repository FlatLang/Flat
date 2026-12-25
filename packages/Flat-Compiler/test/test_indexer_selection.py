"""Exercise exact index keys and replay the production optional-owner predicate."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
ADAPTER = PACKAGE.parent / 'Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveStringAdapter.flat'
BASE = '''package probe
class Buffer {
    var Int left = 1
    var Int right = 2
    this[Int i] -> Int { get { return left; } set { left = value; } }
'''
SECOND = 'this[Bool f] -> Int { get { return right; } set { right = value; } }'
WRITE = '''let b = Buffer()
        b[4] = 8
        b[true] = 9
        let x = b[4]
        let y = b[true]
        external { console.log(#{x}, #{y}); }'''
ARG = 'let x = Main.take(Buffer()[true])\n external { console.log(#{x}); }'


class IndexerSelection(unittest.TestCase):
    def check_sources(self, source, model, expected=None, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            main, other = Path(tmp, 'Main.flat'), Path(tmp, 'ZBuffer.flat' if 'class ZBuffer' in model else 'Buffer.flat')
            main.write_text(source)
            other.write_text(model)
            for first, second in ((main, other), (other, main)):
                with self.subTest(first=first.name, error=error, expected=expected):
                    out = first.with_suffix('.js')
                    run = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', first, second,
                                          '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                         cwd=tmp, text=True, capture_output=True, timeout=90)
                    log = run.stdout + run.stderr
                    if error:
                        self.assertEqual(run.returncode, 1, log[-800:])
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['cleanupSettled'])
                        self.assertEqual(report['diagnosticCount'], 1)
                        self.assertIn(error, str(report))
                    else:
                        self.assertEqual(run.returncode, 0, log[-1000:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), expected)

    def caller(self, body, statement, **checks):
        self.check_sources('package probe\nclass Main { public static take(Int n) -> Int => n\n'
                           ' public static main() { ' + statement + ' } }', BASE + body + '\n}', **checks)

    def test_write(self):
        self.caller(SECOND, WRITE, expected='8 9\n')
        self.caller(SECOND, WRITE.replace('b[true] =', 'let z = b[true] ='), expected='8 9\n')
        self.caller(SECOND, WRITE.replace('= 9', '= false'), error="Argument 1 of 'primitive:Bool'")
        self.caller(SECOND, WRITE.replace('[true] =', '[null] ='), error="Argument 0 of 'null'")
        self.caller('this[Bool f] => this[7]', WRITE, error='Indexed receiver does not declare a setter')

    def test_conversion_does_not_borrow_setter(self):
        model = BASE.replace('this[Int i]', 'this[Long i]') + 'this[Int i] => 2\n}'
        for prefix in ('', 'let assigned = '):
            self.check_sources('package probe\nclass Main { public static main() { let b = Buffer()\n'
                               + prefix + 'b[4] = 9\n} }', model, error='Indexed receiver does not declare a setter')

    def test_typed_argument(self):
        self.caller('this[Bool f] => this[7]', ARG, expected='1\n')
        self.caller('this[Bool f] => false', ARG, error="No overload of 'take'")

    def test_late_typed_argument(self):
        for result, checks in [('this[7]', dict(expected='1\n')), ('false', dict(error="No overload of 'take'"))]:
            self.check_sources('package probe\nclass Main { public static take(Int n) -> Int => n\n'
                               ' public static main() { ' + ARG.replace('Buffer', 'ZBuffer') + ' } }',
                               BASE.replace('Buffer', 'ZBuffer') + 'this[Bool f] => ' + result + '\n}', **checks)

    def test_nonliteral_readiness(self):
        model = '''package probe
class ZBuffer {
    this[Int i] -> Int { get { return i; } }
    this[Bool f] => this[7]
}'''
        for params, init, key, arg in [('Bool key', '', 'key', 'true'),
                                       ('', 'let key = true', 'key', ''),
                                       ('Bool key', 'let alias = key', 'alias', 'true'),
                                       ('', 'let ZBuffer = ZBuffer()\n let key = true', 'key', '')]:
            receiver = 'ZBuffer' if 'let ZBuffer' in init else 'ZBuffer()'
            main = '''package probe
class Main {
    public static take(Int n) -> Int => n
    public static read(PARAMS) -> Int {
        INIT
        return Main.take(RECEIVER[KEY])
    }
    public static main() { let n = Main.read(ARG)
        external { console.log(#{n}); } }
}'''.replace('PARAMS', params).replace('INIT', init).replace('RECEIVER', receiver).replace('KEY', key).replace('ARG', arg)
            with self.subTest(init=init):
                self.check_sources(main, model, expected='7\n')
        duplicate = main.replace('read()', 'read(Int key)', 1).replace('Main.read()', 'Main.read(4)')
        self.check_sources(duplicate, model, error="Duplicate local 'key'")

    def test_independent_index_reads(self):
        def unit(name, peer, entry):
            return ('package probe\nclass ' + name + ' { ' + slots + '\n public static read(Bool key) -> Int { return '
                    + peer + '()[key]; }\n' + entry + ' }')

        for slots in ('this[Int i] => i\n this[Bool f] -> Int { get { return 7; } }',
                      'this[Bool f] -> Int { get { return 7; } } this[Int i] => i\n'):
            with self.subTest(slots=slots):
                self.check_sources(unit('Main', 'ZBuffer', '''public static main() { let a = Main.read(true)
                    let b = ZBuffer.read(false)
                    external { console.log(#{a}, #{b}); } }'''), unit('ZBuffer', 'Main', ''), expected='7 7\n')

    def test_readiness_snapshot(self):
        text = (ADAPTER.parent / 'PrimitiveClassPartitionBinder.flat').read_text()
        body = text.split('    readinessKey(', 1)[1].split('    awaitInExpression(', 1)[0]
        start = body.index('let expression = typed.expression')
        snapshot = body[start:body.index('\n        }', start)]
        model = '''package probe
class Type { public construct(visible Int value) {} }
class Expression { public construct(visible Type semanticType) {} }
class Result { public construct(visible Expression? expression) {} }
'''
        main = '''package probe
class Main {
    public static key(Result typed) -> Type? {
        SNAPSHOT
        return null
    }
    public static main() {
        let hit = key(Result(Expression(Type(1)))) != null
        let miss = key(Result(null)) != null
        external { console.log(#{hit}, #{miss}); }
    }
}'''
        self.check_sources(main.replace('SNAPSHOT', snapshot), model, expected='true false\n')
        self.check_sources(main.replace('SNAPSHOT', 'if (typed.expression) return typed.expression.semanticType'),
                           model, error="Unknown member 'semanticType'")

    def test_private(self):
        for body in (SECOND, 'this[Bool f] => 3'):
            self.caller('private ' + body, 'let x = Buffer()[true]', error="Argument 0 of 'primitive:Bool'")
        self.caller('private ' + SECOND, WRITE, error="Argument 0 of 'primitive:Bool'")
        self.caller('private ' + SECOND + '\n public read() -> Int => this[true]',
                    ARG.replace('Buffer()[true]', 'Buffer().read()'), expected='2\n')

    def test_optional_owners(self):
        text = ADAPTER.read_text()
        start = text.index('for (candidate in callables)', text.index('public static indexedRead'))
        guard = text[start:text.index('let applied =', start)]
        model = '''package probe
class Type { public construct(visible Int id) {} public value() -> Int => id }
class Kind { visible String symbolKind => "array-getter" }
class CallableSignature { visible Kind identity => Kind() public construct(visible Type? ownerType) {} }
'''
        main = '''package probe
class Main {
    public static matches(CallableSignature[] callables, CallableSignature getter) -> Bool {
        GUARD
            return true
        }
        return false
    }
    public static main() {
        let a = CallableSignature(Type(1))
        let b = CallableSignature(Type(2))
        let absent = CallableSignature(null)
        let hit = matches([absent, b, a], a)
        let miss = matches([absent, b], a)
        let none = matches([a], absent)
        external { console.log(#{hit}, #{miss}, #{none}); }
    }
}'''
        self.check_sources(main.replace('GUARD', guard), model, expected='true false false\n')
        for name in ('candidateOwner', 'getterOwner'):
            invalid = guard.replace('!' + name + ' ||', '')
            self.assertNotEqual(invalid, guard)
            self.check_sources(main.replace('GUARD', invalid), model, error="No overload of 'value'")
