"""Check Interval's optional declarations with a supplied Flat compiler script."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def check(compiler):
    folder = Path(__file__).resolve().parents[1] / 'src/flat/time/interval'
    count = 0
    for name in ('Interval', 'BoundlessInterval'):
        text = (folder / (name + '.flat')).read_text()
        for param in re.findall(r'(?:this )?\w+\?? \w+ = null', text):
            count += 1
            for strict in (False, True):
                declaration = param.replace('?', '') if strict else param
                with tempfile.TemporaryDirectory() as tmp:
                    src = Path(tmp) / 'Main.flat'
                    out = src.with_suffix('.js')
                    field = 'public ' + param[5:].split(' =')[0] if param.startswith('this ') else ''
                    line = 'class Sample { ' + field + '\npublic construct(' + declaration + ') {} }'
                    src.write_text('package probe\nclass DateTime {}\nclass Interval {}\n' + line +
                                   '\nclass Main { public static main() { let sample = Sample() } }\n')
                    result = subprocess.run(['node', compiler, src, '-target', 'es6', '-main',
                                             'probe/Main', '-o', out], cwd=tmp, capture_output=True,
                                            text=True, timeout=30)
                    log = result.stdout + result.stderr
                    if not strict:
                        assert result.returncode == 0 and out.is_file(), log[-700:]
                        subprocess.run(['node', out], check=True, timeout=10)
                        continue
                    assert result.returncode != 0 and not out.exists(), declaration
                    batch = next(json.loads(s) for s in log.splitlines()
                                 if s.startswith('{"schema":"flat.compiler.diagnostics.v1"'))
                    record, = batch['records']
                    assert record['code'] == 'binding.parameter-null-default', record
                    span = record['range']
                    column = line.splitlines()[-1].index('null') + 1
                    assert (span['startLine'], span['startColumn'], span['endLine'],
                            span['endColumn']) == (5, column, 5, column + 4), span
    assert count == 9, count


if __name__ == '__main__':
    check(Path(sys.argv[1]).resolve())
