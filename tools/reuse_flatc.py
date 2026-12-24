r"""Developer-only private flatc.js reuse. Never use for cold acceptance.

In a fresh, quiet private checkout with trusted Maven, JDK, offline cache and
no overrides, before isolating HOME (requires packages/Flat/target absent):

JAVA_SEED=$(python3 tools/reuse_flatc.py build-java) || exit 1

Keep this trusted INPUT_SHA256:JAR_SHA256 separately from flatc.jar. Copy the
exact jar and supply that receipt for reuse. Never derive a receipt from an
existing jar. Inputs cover packages/Flat/pom.xml, its src tree and local .mvn
configuration, not external tools or caches. On failure start fresh. Receipts
are not signatures; use trusted storage and checkouts only.

For repeated private checkouts after Flat edits, build the Java ES6 backend
once with a disposable offline Maven repository copy (omit flat/flat), absent
Flat-ES6/target and the same trusted tools and environment throughout:

python3 tools/reuse_flatc.py build-backend --java-seed "$JAVA_SEED" /private/m2

Keep stdout separately as BACKEND_SEED and save packages/Flat-ES6/target/flat-es6.jar.
With the same verified flatc.jar in another fresh checkout, before bootstrapping:

python3 tools/reuse_flatc.py copy-backend --java-seed "$JAVA_SEED" "$BACKEND_SEED" /private/saved.jar

This skips only offline registration and backend packaging, never Flat compilation.
With the three seeds in place, fresh private
HOME=FLAT_HOME (Flat-ES6/master linked as in cold-eight), AIRSHIP_LOCK_FILE_ENABLED=false,
real JDK bin on PATH (not a launcher shim), LC_ALL=C and
no tool overrides, record `python3 tools/reuse_flatc.py key --java-seed "$JAVA_SEED"`
before and after this *separate*, successful bootstrap with no preexisting
index.js. Stop on any error:

node packages/Airship/dist/airship.js --use-links -f packages/Flat-Compiler \
  --flatc-runtime java --flatc-jar "$PWD/packages/Flat/target/flatc.jar" install flatc -t es6

Only if equal, retain KEY:SHA256 (SHA256 of packages/Flat-Compiler/dist/es6/index.js)
as a trusted receipt separately from the script. Never stamp an unknown binary
with the consumer's key. In another quiet checkout with the same seeds/runtime:

python3 tools/reuse_flatc.py copy --java-seed "$JAVA_SEED" KEY:SHA256 /private/saved.js /private/new/flatc.js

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
import subprocess
import sys
import tempfile

JAR = 'packages/Flat/target/flatc.jar'
BACKEND = 'packages/Flat-ES6/target/flat-es6.jar'
CONFIG = ('.envrc', 'flake.nix', 'flake.lock', 'packages/Airship/dist/airship.js',
          BACKEND)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def regular_digest(path):
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f'expected regular input: {path}')
    return digest(path)


def java_inputs(root, name='Flat'):
    package = root / 'packages' / name
    inputs = {'pom.xml': regular_digest(package / 'pom.xml')}
    pending = [package / 'src']
    for parent in (root, package.parent, package):
        config = parent / '.mvn'
        if config.exists() or config.is_symlink():
            pending.append(config)
    while pending:
        directory = pending.pop()
        if directory.is_symlink():
            raise ValueError(f'linked Java input: {directory}')
        for path in directory.iterdir():
            if path.is_dir():
                pending.append(path)
            else:
                inputs[path.relative_to(root).as_posix()] = regular_digest(path)
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def build_java(root):
    root = root.resolve(strict=True)
    jar = root / JAR
    # Require a clean build without deleting anything or needing the clean plugin.
    if jar.parent.exists() or jar.parent.is_symlink():
        raise ValueError('expected absent packages/Flat/target; use a fresh private checkout')
    before = java_inputs(root)
    subprocess.run(['mvn', '-o', '-f', 'packages/Flat/pom.xml', '-DskipTests', 'package'],
                   cwd=root, check=True, stdout=sys.stderr)
    if before != java_inputs(root):
        raise ValueError('Java inputs changed during build')
    checksum = regular_digest(jar)
    if not jar.stat().st_size:
        raise ValueError('empty flatc.jar')
    return f'{before}:{checksum}'


def verify_java(root, java_seed):
    checksum = regular_digest(root / JAR)
    if java_seed != f'{java_inputs(root)}:{checksum}':
        raise ValueError('Java seed mismatch: run build-java in a fresh private checkout')
    return checksum


def backend_key(root, java_seed):
    verify_java(root, java_seed)
    inputs = [digest(Path(__file__)), java_seed, java_inputs(root, 'Flat-ES6')]
    return hashlib.sha256(json.dumps(inputs).encode()).hexdigest()


def build_backend(root, java_seed, repo):
    root = root.resolve(strict=True)
    repo = repo.resolve(strict=True)
    jar = root / BACKEND
    if jar.parent.exists() or jar.parent.is_symlink():
        raise ValueError('expected absent Flat-ES6/target')
    coordinate = repo / 'flat/flat'
    if (not repo.is_dir() or coordinate.exists() or coordinate.is_symlink() or
            coordinate.parent.is_symlink()):
        raise ValueError('expected private Maven repository without flat/flat registration')
    before = backend_key(root, java_seed)
    mvn = ['mvn', '-o', '-B', f'-Dmaven.repo.local={repo}', '-f']
    subprocess.run(mvn + ['packages/Flat/pom.xml', 'install:install-file', f'-Dfile={root / JAR}',
                          '-DgroupId=flat', '-DartifactId=flat', '-Dversion=1.0-SNAPSHOT',
                          '-Dpackaging=jar', '-DgeneratePom=true'],
                   cwd=root, check=True, stdout=sys.stderr)
    registered = coordinate / '1.0-SNAPSHOT/flat-1.0-SNAPSHOT.jar'
    if regular_digest(registered) != verify_java(root, java_seed):
        raise ValueError('Java registration mismatch')
    subprocess.run(mvn + ['packages/Flat-ES6/pom.xml', '-DskipTests', 'package'],
                   cwd=root, check=True, stdout=sys.stderr)
    if before != backend_key(root, java_seed):
        raise ValueError('backend inputs changed during build')
    checksum = regular_digest(jar)
    if not jar.stat().st_size:
        raise ValueError('empty backend')
    return f'{before}:{checksum}'


def copy_backend(root, java_seed, receipt, saved):
    root = root.resolve(strict=True)
    output = root / BACKEND
    if output.parent.is_symlink():
        raise ValueError('linked backend target')
    expected, _, checksum = receipt.partition(':')
    if expected != backend_key(root, java_seed):
        raise ValueError('backend input mismatch')
    output.parent.mkdir(exist_ok=True)
    publish(saved, output, checksum)


def key(root, java_seed):
    root = root.resolve(strict=True)
    checksum = verify_java(root, java_seed)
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
        inputs[path.relative_to(root).as_posix()] = regular_digest(path)

    inputs[JAR] = checksum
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


def restore(root, receipt, script, output, java_seed):
    expected, separator, checksum = receipt.partition(':')
    if not separator or expected != key(root, java_seed):
        raise ValueError('compiler input mismatch')
    publish(script, output, checksum)


def publish(script, output, checksum):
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
    commands.add_parser('build-java')
    backend = commands.add_parser('build-backend')
    backend.add_argument('--java-seed', required=True)
    backend.add_argument('repo', type=Path)
    saved = commands.add_parser('copy-backend')
    saved.add_argument('--java-seed', required=True)
    saved.add_argument('receipt')
    saved.add_argument('jar', type=Path)
    commands.add_parser('key').add_argument('--java-seed', required=True)
    copy = commands.add_parser('copy')
    copy.add_argument('--java-seed', required=True)
    copy.add_argument('receipt')
    copy.add_argument('script', type=Path)
    copy.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'build-java':
            print(build_java(Path.cwd()))
        elif args.command == 'build-backend':
            print(build_backend(Path.cwd(), args.java_seed, args.repo))
        elif args.command == 'copy-backend':
            copy_backend(Path.cwd(), args.java_seed, args.receipt, args.jar)
        elif args.command == 'key':
            print(key(Path.cwd(), args.java_seed))
        else:
            restore(Path.cwd(), args.receipt, args.script, args.output, args.java_seed)
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f'flatc reuse refused: {error}\n')
