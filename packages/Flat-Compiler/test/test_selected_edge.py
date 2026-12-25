"""Exercise the binder's selected-signature callbacks in both input orders."""
import re
import unittest

import test_native_scope as harness
from test_runtime_location import BINDER

MODEL = '''package probe
class Exception { public construct(String message) {} }
class Identity { public construct(visible String value) {} }
class Signature { public construct(visible Identity identity) {} }
class Resolution { public construct(visible Signature? selected) {} }
class Edge { public construct(visible Signature target, visible Int id) {} }
class Candidates {
    public construct(visible Edge[] entries) {}
    public firstOrNull(test(Edge candidate) -> Bool) -> Edge? => null {
        for (entry in entries) {
            if (test(entry)) return entry
        }
    }
}
class Binder {
    public lookup(Candidates edges, Resolution resolution) -> Edge? => null {
BODY
    }
}
'''
MAIN = '''package probe
class Main { public static main() {
    let other = Edge(Signature(Identity("sum:1")), 1)
    let hit = Edge(Signature(Identity("sum:2")), 2)
    let later = Edge(Signature(Identity("sum:2")), 3)
    let resolution = Resolution(Signature(Identity("sum:2")))
    let binder = Binder()
    let found = binder.lookup(Candidates([other, hit, later]), resolution)
    external { console.log(#{found} === #{hit}); }
} }
'''


class SelectedEdge(unittest.TestCase):
    check = harness.NativeScope.check

    def test_selected(self):
        source = BINDER.read_text()
        branch = source.split('    namedConstructorEdge(String name,', 1)[1].split('\n    }', 1)[0]
        body = branch[branch.index('let selected = resolution.selected'):]
        self.check(MODEL.replace('BODY', body), 'true\n', main_source=MAIN)
        callbacks = re.findall(r'let selected = resolution.selected\s+if \(!selected\) throw Exception\("Callback call has no selected signature"\).*?return result', source, re.S)
        self.assertEqual(len(callbacks), 2)
        for index, callback in enumerate(callbacks):
            with self.subTest(callback=index):
                self.check(MODEL.replace('BODY', callback.replace('boundCalls.', 'edges.')), 'true\n', main_source=MAIN)

    def test_unchecked(self):
        bad = 'return edges.firstOrNull((edge) => edge.target.identity.value == resolution.selected.identity.value)'
        self.check(MODEL.replace('BODY', bad), None, "No overload of 'firstOrNull'", main_source=MAIN)
