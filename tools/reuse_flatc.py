r"""Developer-only private flatc.js reuse. Never use for cold acceptance.

From a quiet private checkout, with the three seeds in place, fresh private
HOME=FLAT_HOME (Flat-ES6/master linked as in cold-eight), AIRSHIP_LOCK_FILE_ENABLED=false,
real JDK bin on PATH (not a launcher shim), LC_ALL=C and
no tool overrides, record `python3 tools/reuse_flatc.py key` before and after
this *separate*, successful bootstrap with no preexisting index.js:

node packages/Airship/dist/airship.js --use-links -f packages/Flat-Compiler \
  --flatc-runtime java --flatc-jar "$PWD/packages/Flat/target/flatc.jar" install flatc -t es6

Only if equal, retain KEY:SHA256 (SHA256 of packages/Flat-Compiler/dist/es6/index.js)
as a trusted receipt separately from the script. Never stamp an unknown binary
with the consumer's key. In another quiet checkout with the same seeds/runtime:

python3 tools/reuse_flatc.py copy KEY:SHA256 /private/saved.js /private/new/flatc.js

Use that fresh path as FLATC_SCRIPT only on success. No lookup, build or fallback.
"""
import argparse
from fnmatch import fnmatchcase
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import tempfile

CONFIG = ('.envrc', 'flake.nix', 'flake.lock', 'packages/Airship/dist/airship.js',
          'packages/Flat/target/flatc.jar', 'packages/Flat-ES6/target/flat-es6.jar')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def key(root):
    root = root.resolve(strict=True)
    inputs = {'recipe': digest(Path(__file__)), 'platform': platform.platform()}
    for tool in ('node', 'java'):
        executable = shutil.which(tool)
        if not executable:
            raise ValueError(f'missing {tool}')
        binary = Path(executable).resolve(strict=True)
        inputs[tool] = (str(binary), digest(binary))
        if tool == 'java':
            inputs['jdk'] = digest(binary.parents[1] / 'release')
    for name in ('JAVA_HOME', 'JAVA_TOOL_OPTIONS', 'JDK_JAVA_OPTIONS', '_JAVA_OPTIONS',
                 'NODE_OPTIONS', 'NODE_PATH', 'AIRSHIP_LOCK_FILE_ENABLED', 'LC_ALL'):
        inputs[name] = os.getenv(name)

    def record(path):
        if path.resolve(strict=True) != path or not path.is_file():
            raise ValueError(f'expected regular input: {path}')
        inputs[path.relative_to(root).as_posix()] = digest(path)

    for name in CONFIG:
        record(root / name)
    pending = ['Flat-Compiler']
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        package = root / 'packages' / name
        manifest = package / 'flat.json'
        record(manifest)
        data = json.loads(manifest.read_bytes())
        sources = data['sources']
        main = sources['main']
        if (data['name'].replace(' ', '-') != name or main['source'] != 'src' or
                sources['test']['source'] != 'src/**/*_Test*.flat' or
                (name == 'Flat-Compiler' and (sources['flatc']['dependencies'] or
                                               'source' in sources['flatc']))):
            raise ValueError(f'unsupported source layout: {name}')
        for url, version in main['dependencies'].items():
            match = re.fullmatch(r'(?:https://github\.com/|git@github\.com:)FlatLang/([\w-]+)(?:\.git)?', url)
            if not match or version != 'master':
                raise ValueError(f'unsupported dependency: {url}')
            pending.append(match[1])

        # Legacy InstallService passes each test glob as -x for flatc.
        directories = [package / 'src']
        while directories:
            directory = directories.pop()
            if directory.is_symlink():
                raise ValueError(f'linked source: {directory}')
            for path in directory.iterdir():
                if path.is_symlink():
                    raise ValueError(f'linked source: {path}')
                if path.is_dir():
                    directories.append(path)
                elif not (directory != package / 'src' and fnmatchcase(path.name, '*_Test*.flat')):
                    record(path)
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def restore(root, receipt, script, output):
    expected, separator, checksum = receipt.partition(':')
    if not separator or expected != key(root):
        raise ValueError('compiler input mismatch')
    if not script.is_file() or script.is_symlink() or not script.stat().st_size:
        raise ValueError('invalid compiler')
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / 'flatc.js'
        shutil.copyfile(script, staged)
        if digest(staged) != checksum:
            raise ValueError('compiler checksum mismatch')
        os.link(staged, output)  # atomic, no overwrite; never link to the seed


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True, dest='command')
    commands.add_parser('key')
    copy = commands.add_parser('copy')
    copy.add_argument('receipt')
    copy.add_argument('script', type=Path)
    copy.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'key':
            print(key(Path.cwd()))
        else:
            restore(Path.cwd(), args.receipt, args.script, args.output)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f'flatc reuse refused: {error}\n')
