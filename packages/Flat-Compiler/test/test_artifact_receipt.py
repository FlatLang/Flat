"""Exercise the production receipt with deterministic, fallible staging removal."""
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
COMMITTER = PACKAGE.parent / 'Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6ArtifactCommitter.flat'
MAIN = '''package probe
class File { visible var Int attempts }
class Exception {}
class Es6ArtifactFiles {
    public static remove(File file) {
        file.attempts++
        if (file.attempts == 1) throw Exception()
    }
}
class Main {
    public static main() {
        let file = File()
        let receipt = ArtifactCommitReceipt(file)
        let before = receipt.cleanupError
        try { receipt.retryCleanup() } catch (Exception error) {
            let recorded = receipt.cleanupError
            let pending = receipt.cleanupPending
            external js { console.log(#{before} == null, #{recorded} === #{error}, #{pending}); }
        }
        receipt.retryCleanup()
        receipt.retryCleanup()
        let after = receipt.cleanupError
        let pendingAfter = receipt.cleanupPending
        let published = receipt.published
        let count = file.attempts
        external js { console.log(#{after} == null, #{pendingAfter}, #{published}, #{count}); }
    }
}
'''


class ArtifactReceipt(unittest.TestCase):
    def check(self, strict='', error=None, program=MAIN):
        text = COMMITTER.read_text()
        receipt = text[text.index('class ArtifactCommitReceipt'):text.index('/** A truthful failure')]
        with tempfile.TemporaryDirectory() as tmp:
            main, source = Path(tmp) / 'Main.flat', Path(tmp) / 'ArtifactCommitReceipt.flat'
            main.write_text(program)
            if strict:
                self.assertIn(strict, receipt)
                receipt = receipt.replace(strict, strict.replace('?', ''))
            source.write_text('package probe\n' + receipt)
            for first, second in [(main, source), (source, main)]:
                with self.subTest(first=first.name, strict=strict):
                    out = first.with_suffix('.js')
                    result = subprocess.run(['node', PACKAGE / 'dist/es6/index.js', first, second,
                                             '-target', 'es6', '-main', 'probe/Main', '-o', out],
                                            cwd=tmp, capture_output=True, text=True, timeout=60)
                    log = result.stdout + result.stderr
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(error, log[-1200:])
                        self.assertFalse(out.exists())
                    else:
                        self.assertEqual(result.returncode, 0, log[-750:])
                        self.assertEqual(subprocess.check_output(['node', out], cwd=tmp,
                                         text=True, timeout=10), 'true true true\ntrue false true 2\n')

    def test_failure_then_idempotent_retry(self):
        self.check()

    def test_required_storage_cannot_be_cleared(self):
        self.check('File? staging', 'Field assignment type mismatch')
        self.check('Exception? failure', 'Field assignment type mismatch')
        self.check('Exception? cleanupError', "Method 'cleanupError' cannot return")

    def test_constructor_still_requires_staging(self):
        self.check(error="No overload of 'ArtifactCommitReceipt'", program=MAIN.replace(
            'ArtifactCommitReceipt(file)', 'ArtifactCommitReceipt(null)'))
