"""Exercise the actual Models getters and trim guards without adding Models to Core."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

PACKAGES = Path(__file__).resolve().parents[2]
CLI = PACKAGES / 'Flat-Compiler/dist/es6/index.js'
CORE = PACKAGES / 'Flat-Core/src'
MODELS = PACKAGES / 'Flat-Compiler-Models/src/flat/compiler/models'
PROBE = '''package probe
import flat/compiler/models
import flat/exception
class Probe {
    public static main() {
        let snapshot = SourceSnapshotIdentity(SourceIdentity("file"), "rev")
        let syntax = SyntaxIslandIdentity(snapshot, "header", 2)
        let d = DeclarationIdentity(syntax, "class", "Box")
        if (d.value != "file@rev:header:2:declaration:class:Box") throw Exception("bad initial key")
        external js { console.log("cold-key:ok"); }
    }
}
'''


class CoreIdentity(unittest.TestCase):
    def test_cold_declaration_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            probe, output = root / 'Probe.flat', root / 'probe.js'
            probe.write_text(PROBE)
            models = [MODELS / (name + 'Identity.flat') for name in
                      ('Source', 'SourceSnapshot', 'SyntaxIsland', 'Declaration')]
            result = subprocess.run(['node', CLI, probe, *models, '-l', CORE, '-x', CORE / '**/*_Test*.flat',
                                     '-target', 'es6', '-target-runtime', 'node', '-main', 'probe/Probe', '-o', output],
                                    cwd=root, text=True, capture_output=True, timeout=1200)
            log = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, log[-1500:])
            frames = [json.loads(line) for line in log.splitlines() if line.startswith('{')]
            sources = [Path(f['identity']) for f in frames if f['schema'] == 'flat.compiler.invocation-source.v1']
            core = [p for p in CORE.rglob('*.flat') if '_Test' not in p.name and not p.name.endswith('.java.flat')]
            self.assertCountEqual(sources, [probe, *models, *core])
            run = subprocess.run(['node', output], cwd=root, text=True, capture_output=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual((run.stdout, run.stderr), ('cold-key:ok\n', ''))
