"""Run writer result constructors with local diagnostic and payload stand-ins."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
WRITER = PACKAGE.parent / 'Flat-ES6-Bound-Writer/src/flat/writer/es6/bound'


class WriterResults(unittest.TestCase):
    def test_cancelled_assembly_has_no_result(self):
        from test_guard_write import GuardWrite

        fixture = (WRITER / 'Es6FragmentAssembler_Test.flat').read_text()
        block = fixture.split('let cancelled = Exception("controlled cancellation")\n', 1)[1].split('            stop++', 1)[0]
        model = '''package probe
class Exception {}
class Es6AssemblyResult {}
class Test<X> {
    public construct(visible X data) {}
    public toBe(X other) { external js { console.log(#{data} === #{other}); } }
    public static expect<T>(T obj) -> Test<T> => Test<T>(obj)
}
class Es6FragmentAssembler {
    public construct(Int size) {}
    public assembleTypeSections(Int[] sections, String entry, checkpoint()) -> Es6AssemblyResult {
        checkpoint()
        checkpoint()
        return Es6AssemblyResult()
    }
}
'''
        main = '''package probe
class Main {
    public static main() {
        let section = 1
        var Int stop = 1
        while (stop <= 2) {
            var Int visited
            let cancelled = Exception()
BLOCK
            external js { console.log(#{visited}); }
            stop++
        }
    }
}
'''.replace('BLOCK', block.replace('expect(', 'Test.expect('))
        array = PACKAGE / 'test-fixtures/field-array-literal/Array.flat'
        extra = [('Array.flat', array.read_text())]
        GuardWrite.check(self, main, support=model, extra=extra, expected='true\ntrue\n1\ntrue\ntrue\n2\n')
        declaration = 'var Es6AssemblyResult? result = null'
        GuardWrite.check(self, main.replace(declaration, 'var Es6AssemblyResult result'),
                         ('type.call-no-match', "'toBe'", (18, 13, 18, 32), (96, 102)), support=model, extra=extra)
        partial = main.replace(declaration, 'var Es6AssemblyResult? result = Es6AssemblyResult()')
        GuardWrite.check(self, partial, support=model, extra=extra, expected='true\nfalse\n1\ntrue\nfalse\n2\n')
        GuardWrite.check(self, main.replace('throw cancelled', 'throw Exception()'), support=model, extra=extra,
                         expected='false\ntrue\n1\nfalse\ntrue\n2\n')

    def test_assembly_payloads(self):
        from test_guard_write import GuardWrite

        fixture = (WRITER / 'Es6FragmentAssembler_Test.flat').read_text()
        result = (WRITER / 'Es6AssemblyResult.flat').read_text().replace('package flat/writer/es6/bound', 'package probe')
        helpers = fixture.split('testable class {', 1)[1].split('    test `', 1)[0]
        model = '''package probe
class Exception { public construct(String message) {} }
class Es6BackendDiagnostic { public construct(visible String code) {} }
'''
        string = '''package flat
class String {
    public construct(visible native String text) {}
    public startsWith(String prefix) -> Bool {
        var Bool matches
        external js { #{matches} = #{text}.startsWith(#{prefix.text}); }
        return matches
    }
}
'''
        main = '''package probe
class Main {
HELPERS
    public produce(Es6AssemblyResult value) -> Es6AssemblyResult {
        external js { console.log("assemble"); }
        return value
    }
    public commit(Int destination, String code) { external js { console.log(#{code.text}); } }
    public read(Es6AssemblyResult value) {
BLOCK
    }
    public static main() {
        let success = Es6AssemblyResult("DM(async () => {")
        let failure = Es6AssemblyResult(null, Es6BackendDiagnostic("es6.type-declaration-cycle"))
        let probe = Main()
        probe.read(GOOD)
        try { probe.read(BAD) }
        catch (Exception error) { external js { console.log("missing"); } }
    }
}
'''.replace('HELPERS', helpers)
        producer = 'Es6FragmentAssembler(1).assembleTypeSections([section], "main();")'
        code = fixture.split('let code = ', 1)[1].splitlines()[0].replace(producer, 'produce(value)')
        prefix = fixture.split('expect(code.startsWith', 1)[1].split(').toBe', 1)[0]
        cycle = next(line for line in fixture.splitlines() if 'es6.type-declaration-cycle' in line)
        diagnostic = cycle.split('expect(', 1)[1].split(').toBe', 1)[0].replace('cycle', 'produce(value)')
        argument = fixture.split('commit(destination, ', 1)[1].splitlines()[0][:-1].replace('assembled', 'produce(value)')
        extra = [('String.flat', string), ('Es6AssemblyResult.flat', result)]
        for unchecked, error in [
            ('let code = produce(value).code\n        let match = code.startsWith("DM")',
             ('type.call-no-match', "'startsWith'", (12, 21, 12, 25))),
            ('let message = produce(value).diagnostic.code',
             ('binding.unresolved-member', "Unknown member 'code'", (11, 23, 11, 53))),
            ('commit(1, produce(value).code)', ('type.call-no-match', "'commit'", (11, 9, 11, 39))),
        ]:
            program = main.replace(helpers, '\n').replace('BLOCK', '        ' + unchecked)
            program = program.replace('GOOD', 'success').replace('BAD', 'failure')
            GuardWrite.check(self, program, error, support=model, extra=extra)
        for block, output, good, bad in [
            (f'let code = {code}\n        let match = code.startsWith{prefix}\n        external js {{ console.log(#{{match}}); }}',
             'true', 'success', 'failure'),
            (f'let message = {diagnostic}\n        external js {{ console.log(#{{message.text}}); }}',
             'es6.type-declaration-cycle', 'failure', 'success'),
            (f'commit(1, {argument})', 'DM(async () => {', 'success', 'failure'),
        ]:
            program = main.replace('BLOCK', '        ' + block).replace('GOOD', good).replace('BAD', bad)
            GuardWrite.check(self, program, support=model, extra=[('String.flat', string), ('Es6AssemblyResult.flat', result)],
                             expected=f'assemble\n{output}\nassemble\nmissing\n')

    def test_floating_literal_payload(self):
        from test_guard_write import GuardWrite

        fixture = (WRITER / 'Es6FloatingLiteralExecution_Test.flat').read_text()
        types = PACKAGE.parent / 'Flat-Type-System/src/flat/semantic/types'
        result = (types / 'FloatingLiteralResult.flat').read_text().replace('package flat/semantic/types', 'package probe')
        block = fixture.split('expect(checked.valid).toBe(true)\n', 1)[1].split('            let lowered', 1)[0]
        model = '''package probe
class Exception { public construct(String message) {} }
class TypeDiagnostic {}
class LiteralType { public construct(visible Int range, visible Int semanticType, visible String sourceValue) {} }
class BoundLiteralExpression {
    public construct(visible Int range, visible Int semanticType, visible String sourceValue, visible String? canonicalValue) {
        external js { console.log(#{range}, #{semanticType}, #{sourceValue}, #{canonicalValue}); }
    }
}
'''
        main = '''package probe
class Main {
    public static bind(FloatingLiteralResult checked) {
BLOCK
    }
    public static main() {
        bind(FloatingLiteralResult(LiteralType(46, 32, "-0.000e5"), "-0"))
        try { bind(FloatingLiteralResult(null, null, TypeDiagnostic())) }
        catch (Exception error) { external js { console.log("missing"); } }
    }
}
'''
        extra = [('FloatingLiteralResult.flat', result)]
        GuardWrite.check(self, main.replace('BLOCK', block), support=model, extra=extra,
                         expected='46 32 -0.000e5 -0\nmissing\n')
        unchecked = '            let literal = BoundLiteralExpression(checked.literal.range, 32, "-0")'
        GuardWrite.check(self, main.replace('BLOCK', unchecked),
                         ('binding.unresolved-member', "Unknown member 'range'", (4, 50, 4, 71), (18, 23)),
                         support=model, extra=extra)

    def test_expression_result_reads(self):
        from test_guard_write import GuardWrite

        fixture = (WRITER / 'Es6ExpressionEmitter_Test.flat').read_text()
        result = (WRITER / 'Es6CodeResult.flat').read_text().replace('package flat/writer/es6/bound', 'package probe')
        string = '''package flat
class String {
    public construct(visible native String text) {}
    public contains(String needle) -> Bool {
        var Bool found
        external js { #{found} = #{text}.includes(#{needle.text}); }
        return found
    }
}
'''
        model = '''package probe
class Exception { public construct(String message) {} }
class Es6BackendDiagnostic { public construct(visible String code, visible Int range) {} }
class Check { public toBe(Bool wanted) {} }
'''
        main = '''package probe
class Main {
    public static expect(Bool value) -> Check { external js { console.log(#{value}); } return Check(); }
    public static main() {
        let emitted = Es6CodeResult("instanceof NumericFamily")
        let rejected = Es6CodeResult(null, Es6BackendDiagnostic("unsupported", 17))
BLOCK
    }
}
'''
        extra = [('String.flat', string), ('Es6CodeResult.flat', result)]
        section = fixture.split('`numeric family unbox dispatch preserves resolved Double projection`', 1)[1]
        success = section.split('expect(emitted.emitted).toBe(true)\n', 1)[1].split('        expect(', 2)
        block = success[0] + '        expect(' + success[1].replace(
            '"instanceof " + Es6NameMangler.mangle(number.declarationIdentity.value)', '"instanceof "')
        check = GuardWrite.check
        check(self, main.replace('BLOCK', block), support=model, extra=extra, expected='true\n')
        failure = section.split('expect(rejected.emitted).toBe(false)\n', 1)[1]
        snapshot, assertion = failure.split('        expect(', 1)
        diagnostic = assertion.split('.code).toBe', 1)[0]
        read = snapshot + f'''        let message = {diagnostic}.code
        let location = {diagnostic}.range
        external js {{ console.log(#{{message.text}}, #{{location}}); }}'''
        check(self, main.replace('BLOCK', read), support=model, extra=extra, expected='unsupported 17\n')
        floating = (WRITER / 'Es6FloatingLiteralExecution_Test.flat').read_text()
        contains = next(line for line in floating.splitlines() if '.contains("Math.fround")' in line)
        check(self, main.replace('BLOCK', contains), support=model, extra=extra, expected='false\n')
        for unchecked, error in [
            ('        expect(emitted.code.contains("instanceof ")).toBe(true)',
             ('type.call-no-match', "'contains'", (7, 16, 7, 28))),
            ('        let code = rejected.diagnostic.code',
             ('binding.unresolved-member', "Unknown member 'code'", (7, 20, 7, 44))),
        ]:
            check(self, main.replace('BLOCK', unchecked), error, support=model, extra=extra)

    def test_exception_fragments_before_directory(self):
        from test_guard_write import GuardWrite

        fixture = (WRITER / 'Es6ExceptionExecution_Test.flat').read_text()
        result = (WRITER / 'Es6EmissionResult.flat').read_text().replace('package flat/writer/es6/bound', 'package probe')
        model = '''package probe
class Exception { public construct(String message) {} }
class Es6BackendDiagnostic {}
class Es6ArtifactFragment { public construct(visible String code) {} }
class Es6UnitOrchestrator {
    public emitType(Bool valid, Int ordinal) -> Es6EmissionResult {
        external js { console.log('type'); }
        if (!valid) return Es6EmissionResult(null, Es6BackendDiagnostic())
        return Es6EmissionResult(Es6ArtifactFragment("type;"))
    }
    public emitFunction(Bool valid, Int ordinal) -> Es6EmissionResult {
        external js { console.log('function'); }
        if (!valid) return Es6EmissionResult(null, Es6BackendDiagnostic())
        return Es6EmissionResult(Es6ArtifactFragment("function;"))
    }
}
'''
        main = '''package probe
class Main {
    public static write(Bool lowered, Bool unit) {
BLOCK
        external js { console.log('directory'); }
        let output = CODE
        external js { console.log(#{output}); }
    }
    public static main() {
        write(true, true)
        try { write(false, false) }
        catch (Object error) { external js { console.log('missing'); } }
    }
}
'''
        for kind, call in [('type', 'emitType(lowered, 0)'), ('function', 'emitFunction(unit, 0)')]:
            with self.subTest(kind=kind):
                start = fixture.rindex('\n', 0, fixture.index('Es6UnitOrchestrator().' + call)) + 1
                section = fixture[start:fixture.index('        let response', start)]
                block = section.split('        let root =', 1)[0].split('        let call =', 1)[0].rstrip()
                code = section.split('.commit(destination, ', 1)[1].splitlines()[0].removesuffix(' +').split(' + ')[-1]
                sample = main.replace('BLOCK', block).replace('CODE', code)
                extra = [('Es6EmissionResult.flat', result)]
                GuardWrite.check(self, sample, support=model, extra=extra,
                                 expected=f'{kind}\ndirectory\n{kind};\n{kind}\nmissing\n')
                unchecked = sample.replace('.requireFragment()', '.fragment')
                self.assertNotEqual(sample, unchecked)
                GuardWrite.check(self, unchecked, ('binding.unresolved-member', "Unknown member 'code'",
                                                  (6, 22, 6, 35)), support=model, extra=extra)

    def test_exception_diagnostic_snapshots(self):
        from test_guard_write import GuardWrite

        fixture = (WRITER / 'Es6ExceptionExecution_Test.flat').read_text()
        results = [(name + '.flat', (WRITER / (name + '.flat')).read_text().replace(
            'package flat/writer/es6/bound', 'package probe')) for name in ('Es6CodeResult', 'Es6EmissionResult')]
        model = '''package probe
class Exception { public construct(String message) {} }
class Es6BackendDiagnostic { public construct(visible String code) {} }
class Es6ArtifactFragment {}
class Es6ExpressionEmitter {
    public emitMemberAccess(Bool access, Es6CodeResult source) -> Es6CodeResult {
        external js { console.log('emit'); }
        if (!access) return source
        return Es6CodeResult(null, Es6BackendDiagnostic("es6.unlowered-safe-field"))
    }
}
class Es6UnitOrchestrator {
    public emitType(Bool input, Int ordinal) -> Es6EmissionResult {
        external js { console.log('emit'); }
        if (!input) return Es6EmissionResult(Es6ArtifactFragment())
        return Es6EmissionResult(null, Es6BackendDiagnostic("es6.unlowered-lazy-property"))
    }
}
class Assertion {
    public construct(visible String actual) {}
    public toBe(String wanted) { if (actual != wanted) throw Exception("wrong diagnostic") }
}
'''
        main = '''package probe
class Main {
    public static expect(String actual) -> Assertion => Assertion(actual)
    public static check(Bool access, Bool input) {
BLOCK
    }
    public static main() {
        check(true, true)
        try { check(false, false) }
        catch (Object error) { external js { console.log('missing'); } }
    }
}
'''
        for before, code in [('receiver, "count", field, safeAccess: true)', 'es6.unlowered-safe-field'),
                             ('[method], fixture.range())', 'es6.unlowered-lazy-property')]:
            with self.subTest(code=code):
                end = f'.toBe("{code}")'
                block = fixture.split(before + '\n', 1)[1].split(end, 1)[0] + end
                GuardWrite.check(self, main.replace('BLOCK', block), support=model, extra=results,
                                 expected='emit\nemit\nmissing\n')
                # Keep the named constructor and expect call intact, removing only the guard.
                unsafe = '\n'.join(line for line in block.splitlines() if 'if (!diagnostic)' not in line)
                self.assertNotEqual(block, unsafe)
                GuardWrite.check(self, main.replace('BLOCK', unsafe),
                                 ('binding.unresolved-member', "Unknown member 'code'", (6, 16, 6, 31)),
                                 support=model, extra=results)

    def test_lowered_return_payload(self):
        from test_guard_write import GuardWrite

        fixture = (WRITER / 'Es6ExceptionExecution_Test.flat').read_text()
        blocks = fixture.split('let returned = (BoundReturnStatement)statementObject\n')[1:]
        self.assertEqual(len(blocks), 3)
        reads = [block.split('        let emitted = ', 1) for block in blocks]
        snippets = [prefix + '        let emitted = ' + rest.splitlines()[0] for prefix, rest in reads]
        self.assertEqual(len(set(snippets)), 1)
        model = '''package probe
class Exception { public construct(String message) {} }
class BoundExpression {}
class BoundReturnStatement { public construct(visible BoundExpression? value) {} }
class Es6ExpressionOrchestrator {
    public emit(BoundExpression expression) -> Int { external js { console.log('emit'); } return 7; }
}
'''
        main = '''package probe
class Main {
    public static lower(BoundReturnStatement returned) -> Int {
BLOCK
        return emitted
    }
    public static main() {
        let n = lower(BoundReturnStatement(BoundExpression()))
        external js { console.log(#{n}); }
        try { lower(BoundReturnStatement(null)) }
        catch (Object error) { external js { console.log('missing'); } }
    }
}
'''
        check = GuardWrite.check
        check(self, main.replace('BLOCK', snippets[0]), support=model, expected='emit\n7\nmissing\n')
        unsafe = '        let emitted = Es6ExpressionOrchestrator().emit(returned.value)'
        check(self, main.replace('BLOCK', unsafe),
              ('type.call-no-match', "No overload of 'emit'", (4, 23, 4, 50)), support=model)

    def test_constructor_call_requires_code(self):
        fixture = (WRITER / 'Es6ConstructorPlanExecution_Test.flat').read_text()
        call = next(line.strip() for line in fixture.splitlines() if 'calls.add(expressions.emit(' in line)
        result = WRITER / 'Es6CodeResult.flat'
        source = '''package flat/writer/es6/bound
class Exception { public construct(String message) {} }
class Es6BackendDiagnostic {}
class Calls { public add(String value) { external js { console.log(#{value}); } } }
class Main { public static main() {
    let calls = Calls()
    let emission = Es6CodeResult("child()")
    CALL
    let failure = Es6CodeResult(null, Es6BackendDiagnostic())
    try { calls.add(failure.requireCode()) }
    catch (Object error) { external js { console.log('rejected'); } }
} }
'''
        expression = call[call.index('expressions.emit('):call.index('TypeConversion[]))') + len('TypeConversion[]))')]
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp, 'Main.flat')
            for kind, statement in [('fixture', call.replace(expression, 'emission')),
                                    ('unchecked', 'calls.add(emission.code)')]:
                main.write_text(source.replace('CALL', statement))
                for i, files in enumerate(((main, result), (result, main))):
                    with self.subTest(kind=kind, first=files[0].name):
                        out = Path(tmp, f'{kind}{i}.js')
                        proc = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', *files, '-target', 'es6',
                                               '-main', 'flat/writer/es6/bound/Main', '-o', out],
                                              cwd=tmp, text=True, capture_output=True, timeout=60)
                        log = proc.stdout + proc.stderr
                        if kind == 'fixture':
                            self.assertEqual(proc.returncode, 0, log[-600:])
                            self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10),
                                             'child()\nrejected\n')
                            continue
                        self.assertNotEqual(proc.returncode, 0)
                        self.assertFalse(out.exists())
                        report, = (json.loads(line) for line in log.splitlines()
                                   if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                        self.assertTrue(report['complete'], report)
                        record, = report['records']
                        self.assertEqual(record['code'], 'type.call-no-match')
                        self.assertIn("'add'", record['message'])
                        self.assertEqual(Path(record['source']).resolve(), main.resolve())
                        span = record['range']
                        self.assertEqual((span['startLine'], span['startColumn'], span['endLine'], span['endColumn']),
                                         (8, 5, 8, 10))

    def test_checked_fragment(self):
        result = WRITER / 'Es6EmissionResult.flat'
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / 'Main.flat'
            main.write_text('''package flat/writer/es6/bound
class Exception { public construct(String message) {} }
class Es6ArtifactFragment {}
class Es6BackendDiagnostic {}
class Main { public static main() {
    let payload = Es6ArtifactFragment()
    let actual = Es6EmissionResult(payload).requireFragment()
    external js { console.log(#{payload} === #{actual}); }
    let failure = Es6EmissionResult(null, Es6BackendDiagnostic())
    try { failure.requireFragment() }
    catch (Object error) { external js { console.log('rejected'); } }
} }
''')
            for i, files in enumerate(((main, result), (result, main))):
                out = Path(tmp) / f'{i}.js'
                proc = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', *files, '-target', 'es6',
                                       '-main', 'flat/writer/es6/bound/Main', '-o', out],
                                      cwd=tmp, text=True, capture_output=True, timeout=60)
                self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-600:])
                self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'true\nrejected\n')

    def test_result_alternatives(self):
        for name, field, value in [('Es6AssemblyResult', 'code', '""'),
                                   ('Es6CodeResult', 'code', '""'),
                                   ('Es6EmissionResult', 'fragment', 'Es6ArtifactFragment()'),
                                   ('Es6TypeSectionsResult', 'sections', 'Es6TypeSections()')]:
            source = (WRITER / (name + '.flat')).read_text()
            for strict in (False, True):
                with self.subTest(name=name, strict=strict), tempfile.TemporaryDirectory() as tmp:
                    result = Path(tmp) / (name + '.flat')
                    result.write_text(source.replace('? ' + field, ' ' + field) if strict else source)
                    main = Path(tmp) / 'Main.flat'
                    main.write_text('''package flat/writer/es6/bound
class Exception { public construct(String message) {} }
class Es6ArtifactFragment {}
class Es6TypeSections {}
class Es6BackendDiagnostic {}
class Main { public static main() {
    let payload = VALUE
    let diagnostic = Es6BackendDiagnostic()
    let success = RESULT(payload)
    let failure = RESULT(null, diagnostic)
    let ok = success.FLAG
    let failed = failure.FLAG
    let actual = success.FIELD
    let missing = failure.FIELD
    let error = failure.diagnostic
    external js {
        if (!#{ok} || #{failed} || #{actual} !== #{payload} || #{missing} != null || #{error} !== #{diagnostic}) throw Error('result');
        console.log('ok');
    }
} }
'''.replace('VALUE', value).replace('RESULT', name).replace('FIELD', field)
                                    .replace('FLAG', 'assembled' if name == 'Es6AssemblyResult' else 'emitted'))
                    out = main.with_suffix('.js')
                    proc = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', result, main,
                                           '-target', 'es6', '-main', 'flat/writer/es6/bound/Main', '-o', out],
                                          cwd=tmp, text=True, capture_output=True, timeout=60)
                    log = proc.stdout + proc.stderr
                    if not strict:
                        self.assertEqual(proc.returncode, 0, log[-700:])
                        self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'ok\n')
                        continue
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertFalse(out.exists())
                    batch = next(json.loads(line) for line in log.splitlines()
                                 if line.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    record, = batch['records']
                    self.assertEqual(record['code'], 'binding.parameter-null-default')
                    span = record['range']
                    line, text = next((i, s) for i, s in enumerate(result.read_text().splitlines(), 1)
                                      if ' ' + field + ' = null' in s)
                    start = text.index('null') + 1
                    self.assertEqual((span['startLine'], span['startColumn'], span['endColumn']),
                                     (line, start, start + 4))
