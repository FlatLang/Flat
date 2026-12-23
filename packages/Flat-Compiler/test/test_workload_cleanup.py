"""Harness lifecycle only; the production workload is verified separately."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


RUNNER = Path(__file__).resolve().parents[1] / 'dist/es6/test.js'


@unittest.skipUnless(os.name == "posix", "requires a POSIX child launcher")
class WorkloadCleanup(unittest.TestCase):
    def test_completed_schedule_releases_output_before_next_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            package = root / 'Flat-Compiler'
            package.mkdir()
            sibling = package / '.flat-complete-core-schedules-other'
            sibling.mkdir()
            sentinel = sibling / 'workload-1-false.js'
            sentinel.write_text('unrelated')
            sources = root / 'Flat-Core/src'
            sources.mkdir(parents=True)
            for i in range(65):
                (sources / f'C{i}.flat').write_text(f'package demo\nclass C{i} {{}}\n')
            main = root / 'Flat-Core/workloads/ProductionCoreWorkload.flat'
            main.parent.mkdir()
            main.write_text('package core/workloads\nclass ProductionCoreWorkload { '
                            'public static main() { external js { console.log("production-core-workload:ok"); } } }\n')
            evidence = root / 'evidence'
            evidence.mkdir()
            # Observe the actual filesystem at child launch, not after outer finally.
            launcher = root / 'node'
            launcher.write_text('#!/bin/sh\n'
                                'for f in .flat-complete-core-schedules*/workload-*.js; do\n'
                                '  if [ -f "$f" ]; then echo "$f" >> "$SNAPSHOT"; fi\n'
                                'done\nexec "$REAL_NODE" "$@"\n')
            launcher.chmod(0o700)
            snapshot = root / 'launched'
            node = shutil.which('node')
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ['PATH'],
                       REAL_NODE=node, SNAPSHOT=str(snapshot),
                       FLAT_COMPILER_TEST_EVIDENCE_DIRECTORY=str(evidence))
            result = subprocess.run([node, RUNNER, '--workload-execution'], cwd=package,
                                    env=env, capture_output=True, text=True, timeout=180)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            records = [json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')]
            paths = [r['argv'][1] for r in records if r.get('kind') == 'workload-runtime-artifact']
            self.assertEqual(len(paths), 4)
            self.assertEqual(sorted(p.name for p in evidence.iterdir()), sorted(Path(p).name for p in paths))
            self.assertEqual(sentinel.read_text(), 'unrelated')
            self.assertEqual(list(package.iterdir()), [sibling])
            seen = snapshot.read_text().splitlines()
            self.assertEqual([p for p in seen if p != str(sentinel.relative_to(package))], paths)
            self.assertEqual(len({Path(p).parent for p in paths}), 4)
