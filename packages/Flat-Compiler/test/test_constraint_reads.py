"""Replay the binder's nullable constraint reads against a required apply contract."""
from pathlib import Path
import unittest

import test_guard_write

BINDING = Path(__file__).resolve().parents[2] / 'Flat-Name-Binding/src/flat/semantic/binding/primitive'
MODEL = '''package probe
class Type { public construct(visible Int id) {} }
class Parameter { public construct(visible Type? constraint) {} }
class Substitution {
    public apply(Type bound) -> Type { return Type(bound.id + 1) }
}
'''
MAIN = '''package probe
class Main {
    public static check(Parameter parameter) -> Int {
        let substitution = Substitution()
CHECK
        return 0
    }
    public static main() {
        let absent = check(Parameter(null))
        let present = check(Parameter(Type(41)))
        external js { console.log(#{absent}, #{present}); }
    }
}
'''


class ConstraintReads(unittest.TestCase):
    def test_constraint_reads(self):
        for name in ('PrimitiveClassBinder', 'PrimitiveClassParameters'):
            lines = (BINDING / (name + '.flat')).read_text().splitlines()
            sites = [i for i, line in enumerate(lines) if 'substitution.apply(' in line and
                     'constraint' in line and 'parameter.constraint' in '\n'.join(lines[i-3:i+1])]
            self.assertEqual(len(sites), 2 if name == 'PrimitiveClassBinder' else 1)
            for i in sites:
                with self.subTest(name=name, line=i + 1):
                    # Keep the production guard and apply operand independent: a
                    # reread after a valid guard must still fail at the call.
                    prefix = [line.strip() for line in lines[i-3:i+1]]
                    snapshot = next((line for line in prefix if line.startswith('let constraint =')), '')
                    guard = next(line for line in prefix if line.startswith('if (') and 'constraint' in line)
                    call = 'substitution.apply(' + lines[i].split('substitution.apply(')[1].split(')')[0] + ')'
                    if guard.endswith('continue'):
                        body = guard.replace('continue', 'return 0') + '\n        return ' + call + '.id'
                        main = MAIN.replace('        return 0\n', '')
                    else:
                        body = guard.split(' && ')[0] + ') return ' + call + '.id'
                        main = MAIN
                    check = f'        {snapshot}\n        {body}'
                    test_guard_write.GuardWrite.check(self, main.replace('CHECK', check),
                                                     support=MODEL, expected='0 42\n')

    def test_nullable_argument_stays_invalid(self):
        check = '        if (parameter.constraint) return substitution.apply(parameter.constraint).id'
        test_guard_write.GuardWrite.check(self, MAIN.replace('CHECK', check),
            ('type.call-no-match', "No overload of 'apply'", (5, 42, 5, 54), (28, 29)), support=MODEL)
