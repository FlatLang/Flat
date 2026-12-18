"""Run direct return-if blocks through public flatc and Node."""
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'dist/es6/index.js'
LOCALS = '''package probe
class Main {
    static mark(Int value) -> Int {
        external js { globalThis.trace += #{value}; }
        return value
    }
    static select(Int kind) -> Int {
        return if (kind == 1) {
            let name = kind > 0 ?
                mark(1) : mark(9)
            let version = mark(name + 1)
            mark(name + version)
        } else if (kind == 2) { mark(4) } else {
            let lower = mark(5)
            if (kind == 3) { return mark(6) }
            mark(lower + 2)
        }
        throw "unreachable"
    }
    static partial(Bool hit) -> Int {
        return if (hit) { let value = mark(8); value }
        return mark(9)
    }
    public static main() {
        external js { globalThis.trace = ''; }
        mark(select(1))
        mark(select(2))
        mark(select(3))
        mark(select(0))
        mark(partial(true))
        mark(partial(false))
        external js { console.log(globalThis.trace); }
    }
}
'''
GUARD = '''package probe
class Main {
    static mark(Int n) -> Int {
        external js { globalThis.trace += #{n}; }
        return n
    }
    static question(Int n) -> Int {
        return if (n == 0) { mark(1) } else {
            if (mark(n) == 2) { mark(4) }
            question(
                n - 1
            )
        }
    }
    static nested(Bool b) -> Int {
        return if (b) { if (b) { 6 } else { 7 } } else { 8 }
    }
    public static main() {
        external js { globalThis.trace = ''; }
        mark(question(2))
        mark(nested(true))
        external js { console.log(globalThis.trace); }
    }
}
'''
LEVEL = '''package probe
class Settings {
    public construct(visible Int? forced, visible Int? local, visible Int level) {}
    public var Int? loggingLevel {
        get {
            return if (forced != null) { forced } else if (local != null) { local } else { return level }
        }
        set { external js { console.log('setter'); } }
    }
}
class Main {
    public static main() {
        let first = Settings(0, 2, 3).loggingLevel ?: 9
        let second = Settings(null, 2, 3).loggingLevel ?: 9
        let last = Settings(null, null, 3).loggingLevel ?: 9
        external js { console.log(#{first}, #{second}, #{last}); }
    }
}
'''


class ReturnBlockTests(unittest.TestCase):
    def compile_source(self, source, output):
        src = output.with_suffix('.flat')
        src.write_text(source)
        return subprocess.run(['node', CLI, src, '-target', 'es6', '-main', 'probe/Main', '-o', output],
                              cwd=output.parent, capture_output=True, text=True, timeout=120)

    def test_selected_effects_and_explicit_returns(self):
        for source, expected in [(GUARD, '241116\n'), (LOCALS, '1233445665778899\n'), (LEVEL, '0 2 3\n')]:
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(source, output)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(subprocess.check_output(['node', output], text=True, timeout=10), expected)

    def test_invalid_blocks_do_not_emit(self):
        for source, before, after, diagnostic in [
            (GUARD, 'question(\n                n - 1\n            )', '', 'invalid-expression-syntax'),
            (GUARD, 'n - 1', 'unknown', 'Unknown local'),
            (GUARD, 'n - 1', 'true', 'question'),
            (LOCALS, 'mark(4)', 'mark(version)', 'Unknown local'),
            (LOCALS, 'mark(name + version)', '', 'invalid-expression-syntax'),
            (LEVEL, 'return level', 'return false', 'cannot return'),
            (LEVEL, 'return level', 'return level; 1', 'invalid-expression-syntax'),
            (LEVEL, 'return if', 'let result = if', 'invalid-expression-syntax'),
        ]:
            with self.subTest(after=after), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'Main.js'
                result = self.compile_source(source.replace(before, after), output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
