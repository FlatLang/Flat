"""Regex literals use scoped Pattern construction and retain backslashes."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
PATTERN = '''package lib
class Pattern { public construct(visible String pattern) {} }
'''
MAIN = r'''package app
import lib/Pattern
class Main {
    public static main() {
        let regex = /a\.b/;
        let text = regex.pattern
        external { console.log(#{text}); }
    }
}
'''
FIELD = r'''package app
import lib/Pattern
class Main {
    static Pattern matcher = /a\.b/
    public static main() {
        let text = matcher.pattern
        external { console.log(#{text}); }
    }
}
'''


class RegexLiteral(unittest.TestCase):
    def check(self, client=MAIN, owner=PATTERN, error=None, span=None, line=5):
        with tempfile.TemporaryDirectory() as tmp:
            main, pattern = Path(tmp, 'Main.flat'), Path(tmp, 'Pattern.flat')
            main.write_text(client)
            pattern.write_text(owner)
            for i, order in enumerate(((main, pattern), (pattern, main))):
                out = Path(tmp, f'{i}.js')
                result = subprocess.run(['node', CLI, *order, '-target', 'es6', '-main', 'app/Main', '-o', out],
                                        cwd=tmp, capture_output=True, text=True, timeout=60)
                log = result.stdout + result.stderr
                if error is None:
                    self.assertEqual(result.returncode, 0, log[-800:])
                    self.assertEqual(subprocess.check_output(['node', out], text=True, timeout=10), 'a\\.b\n')
                    continue
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out.exists())
                report = next(json.loads(line) for line in log.splitlines() if 'diagnostics.v1' in line)
                self.assertTrue(report['complete'])
                record, = report['records']
                self.assertEqual(record['code'], error)
                self.assertEqual(Path(record['source']).resolve(), main.resolve())
                start, end, first, last = span
                self.assertEqual(record['range'], dict(startLine=line, endLine=line, startColumn=start,
                                                       endColumn=end, startTokenIndex=first, endTokenIndex=last))

    def test_literal(self):
        self.check()

    def test_field(self):
        self.check(client=FIELD)

    def test_field_errors(self):
        self.check(client=FIELD.replace('.b/', '.b/i'), error='binding.regex-flags',
                   line=4, span=(30, 37, 13, 20))
        self.check(client=FIELD, owner=PATTERN.replace('String', 'Int'), error='type.call-no-match',
                   line=4, span=(30, 36, 13, 19))

    def test_literal_errors(self):
        self.check(client=MAIN.replace('b/;', 'b/i;'), error='binding.regex-flags', span=(21, 28, 18, 25))
        self.check(client=MAIN.replace('import lib/Pattern', ''),
                   error='binding.type-unresolved', span=(21, 27, 14, 20))
        self.check(owner=PATTERN.replace('String', 'Int'), error='type.call-no-match', span=(21, 27, 18, 24))

    def test_unterminated(self):
        self.check(client=MAIN.replace('b/;', 'b;'), error='invalid-expression-syntax', span=(21, 22, 18, 19))

    def test_required_regex_result(self):
        import test_structured_returns

        parser = CLI.parents[3] / 'Flat-Parser/src/flat/parser/flat/PrimitiveExpressionParser.flat'
        text = parser.read_text()
        start = text.index('    parseRegex() ->')
        method = text[start:text.index('\n    }', start) + 6]
        # Keep the production signature and terminal path; reduce the scan to one success.
        tail = method[method.rindex('\n        }') + len('\n        }'):]
        source = '''package probe
class Main {
    public ''' + method.splitlines()[0].strip() + '''
        let start = 0
        if (true) return PrimitiveExpressionSyntax()
''' + tail + '''
    syntax(String message, Int index) { throw ParseFailure() }
    syntaxFailure(String message, Int index) -> ParseFailure => ParseFailure()
    public static main() {
        let result = Main().parseRegex()
        external js { console.log(#{result} != null); }
    }
}
'''
        model = 'package probe\nclass PrimitiveExpressionSyntax {}\nclass ParseFailure {}\n'
        test_structured_returns.StructuredReturns.check(self, source, dict(Model=model), 'true\n')
