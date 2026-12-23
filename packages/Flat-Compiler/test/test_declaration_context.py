"""A reusable class binder must be able to clear its optional declaration scope."""
from pathlib import Path
import unittest

import test_guard_write

BINDER = (Path(__file__).resolve().parents[2] /
          'Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveClassBinder.flat')
CONTEXT = 'package probe\nclass PrimitiveResolvedDeclarationContext {}\n'
MAIN = '''package probe
class Main {
    FIELD
    public bind(PARAMETER) -> PrimitiveResolvedDeclarationContext? {
        STORE
        return declarationContext
    }
    public static main() {
        let binder = Main()
        let context = PrimitiveResolvedDeclarationContext()
        let first = binder.bind(context)
        let cleared = binder.bind()
        external js { console.log(#{first} === #{context}, #{cleared} === null); }
    }
}
'''


class DeclarationContext(unittest.TestCase):
    def test_reset(self):
        lines = BINDER.read_text().splitlines()
        field, = (s.strip() for s in lines if s.strip().startswith('var PrimitiveResolvedDeclarationContext')
                  and s.endswith(' declarationContext'))
        parameter, = (s.strip() for s in lines if s.strip().endswith(' resolvedContext = null'))
        store, = (s.strip() for s in lines if s.strip() == 'declarationContext = resolvedContext')
        source = MAIN.replace('PARAMETER', parameter).replace('STORE', store)
        test_guard_write.GuardWrite.check(self, source.replace('FIELD', field), support=CONTEXT,
                                         expected='true true\n')
        required = source.replace('FIELD', 'var PrimitiveResolvedDeclarationContext declarationContext')
        test_guard_write.GuardWrite.check(self, required,
            ('binding.field-assignment-type', "Field assignment type mismatch for 'declarationContext'",
             (5, 30, 5, 45), (23, 24)), support=CONTEXT)
