"""Initialized data fields are named inputs; omitted storage stays per-instance."""
import unittest

import test_structured_returns

MODEL = '''package probe
class AnnotationNode {}
class LetModifier extends AnnotationNode {}
class Other {}
class File {}
data class ParseContext {
    visible var AnnotationNode[] annotations = AnnotationNode[]
    visible File file
}
'''
MAIN = '''package probe
class Main {
    public static main() {
        let context = ParseContext(annotations: [LetModifier()])
        let n = context.annotations.count
        let file = context.file
        external js { console.log(#{n}, #{file} === null); }
    }
}
'''


class AnnotationDefaults(unittest.TestCase):
    check = test_structured_returns.StructuredReturns.check
    array = (test_structured_returns.PACKAGE / 'test-fixtures/field-array-literal/Array.flat').read_text()

    def test_supplied(self):
        self.check(MAIN, dict(Model=MODEL, Array=self.array), '1 true\n')

    def test_omitted(self):
        source = MAIN.replace('annotations: [LetModifier()]', '').replace('        let n =', '''        let first = context.annotations
        let second = ParseContext().annotations
        external js { console.log(#{first} !== #{second}); }
        let n =''')
        self.check(source, dict(Model=MODEL, Array=self.array), 'true\n0 true\n')

    def test_identity(self):
        source = MAIN.replace('let context', 'AnnotationNode[] items = [LetModifier()]\n        let context')
        source = source.replace('annotations: [LetModifier()]', 'annotations: items').replace(
            'let n = context.annotations.count', 'let n = context.annotations').replace('#{n},', '#{n} === #{items},')
        self.check(source, dict(Model=MODEL, Array=self.array), 'true true\n')

    def test_rejections(self):
        for model in (MODEL.replace(' = AnnotationNode[]', ''), MODEL):
            deps = dict(Model=model, Array=self.array)
            for bad, end, stop in [('Other()', 57, 22), ('null', 54, 20)]:
                self.check(MAIN.replace('LetModifier()', bad), deps,
                           error=('type.array-element-conversion', 4, 50, end, 19, stop))
            existing = MAIN.replace('let context', 'LetModifier[] items = [LetModifier()]\n        let context')
            self.check(existing.replace('annotations: [LetModifier()]', 'annotations: items'), deps,
                       error=('type.call-no-match', 5, 23, 55, 24, 30))
