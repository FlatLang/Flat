"""Replay array accessor registration with nullable storage and a required sink."""
from pathlib import Path
import re
import unittest

import test_guard_write

BINDER = (Path(__file__).resolve().parents[2] /
          'Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveClassBinder.flat')
MODEL = '''package probe
class CallableSignature { public construct(visible Int id) {} }
class Registry {
    visible var Int result = 0
    public add(CallableSignature signature) { result = result * 10 + signature.id }
}
'''
MAIN = '''package probe
class Main {
    var CallableSignature? arrayGetter
    var CallableSignature? arraySetter
    public register(Registry constructors) {
BODY
    }
    public static main() {
        let registry = Registry()
        Main().register(registry)
        external js { console.log(#{registry.result}); }
    }
}
'''


class ArraySignatures(unittest.TestCase):
    def test_typed_accessor_round_trip(self):
        main = '''package probe
class Main {
    public static main() {
        let buffer = Buffer()
        buffer[2] = 40
        let result = buffer[0]
        external js { console.log(#{result}); }
    }
}
'''
        support = '''package probe
class Buffer {
    var Int data = 0
    this[Int index] -> Int {
        get { return data + index }
        set { data = value + index }
    }
}
'''
        test_guard_write.GuardWrite.check(self, main, support=support, expected='42\n')

    def test_registration(self):
        source = BINDER.read_text().split('arraySetter = null', 1)[1].split('for (method in syntax.methodValues()', 1)[0]
        # Keep the production nullable slots and required add arguments. Reduce
        # signature construction and the registry's duplicate check, not the reads.
        blocks = re.findall(r'let (getter|setter) = accessorSignature\(override, typeIdentity, type, (false|true)\)\n'
                            r'\s*(if \(!array\w+\) array\w+ = \w+)\n'
                            r'\s*if \(!constructors\.any\([^\n]+\)\) (constructors\.add\(\w+\))', source)
        self.assertEqual([(name, flag) for name, flag, _, _ in blocks],
                         [('getter', 'false'), ('setter', 'true')])
        body = '\n'.join(f'        let {name} = CallableSignature({n})\n        {store}\n        {add}'
                         for n, (name, _, store, add) in enumerate(blocks, 1))
        test_guard_write.GuardWrite.check(self, MAIN.replace('BODY', body), support=MODEL, expected='12\n')

    def test_optional_storage_is_not_a_required_argument(self):
        for field in ('arrayGetter', 'arraySetter'):
            with self.subTest(field=field):
                body = f'        {field} = CallableSignature(1)\n        constructors.add({field})'
                test_guard_write.GuardWrite.check(self, MAIN.replace('BODY', body),
                    ('type.call-no-match', "No overload of 'add'", (7, 9, 7, 21)), support=MODEL)
