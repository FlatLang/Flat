"""Opt-in offline Node toolchain. Use a dedicated private directory, one writer at a time.

python3 tools/offline_toolchain.py ROOT install airship.js index.js  # repeat to upgrade
python3 tools/offline_toolchain.py ROOT airship help
python3 tools/offline_toolchain.py ROOT flatc ...
python3 tools/offline_toolchain.py ROOT rollback

Supply trusted local builds. Hashes detect subsequent damage, not provenance.
Only the pair is installed; normal Airship operations may still need dependencies.
Old releases are retained so a running command never loses its compiler.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ASSETS = ('airship.js', 'index.js')


def identity(directory):
    hashes = []
    for name in ASSETS:
        path = directory / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError(f'missing or invalid asset: {path}')
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(65536), b''):
                digest.update(chunk)
        hashes.append(digest.digest())
    return hashlib.sha256(b''.join(hashes)).hexdigest()


def verified(root, key):
    if not isinstance(key, str) or not re.fullmatch('[0-9a-f]{64}', key):
        raise ValueError('no valid release selected')
    directory = root / key
    if directory.is_symlink() or identity(directory) != key:
        raise ValueError(f'damaged release: {key}')
    return directory


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('root', type=Path)
    parser.add_argument('command', choices=('install', 'rollback', 'airship', 'flatc'))
    parser.add_argument('args', nargs=argparse.REMAINDER)
    options = parser.parse_args()
    root = options.root.absolute()
    command, args = options.command, options.args
    if command == 'install':
        if len(args) != 2:
            parser.error('install requires local airship.js and compiler index.js')
        root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid():
        parser.error('expected a private directory owned by this user')
    state = root / 'releases.json'
    current, previous = json.loads(state.read_text()) if state.exists() else (None, None)
    if command in ('airship', 'flatc'):
        release = verified(root, current)
        if command == 'airship':
            if any(arg.startswith('--flatc-') for arg in args):
                parser.error('compiler selection is fixed for this toolchain')
            args = [release / 'airship.js', '--flatc-runtime', 'flat', '--flatc-script',
                    release / 'index.js', *args]
        else:
            args = [release / 'index.js', *args]
        os.execvp('node', ['node', *args])

    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        if command == 'install':
            if current is not None:
                verified(root, current)  # Never displace a good backup with damaged files.
            candidate = stage / 'candidate'
            candidate.mkdir()
            for source, name in zip(map(Path, args), ASSETS):
                if source.is_symlink() or not source.is_file():
                    parser.error(f'expected a regular file: {source}')
                shutil.copyfile(source, candidate / name)
                subprocess.run(['node', '--check', candidate / name], check=True)
            key = identity(candidate)
            if not (root / key).exists():
                candidate.rename(root / key)
            if key != current:
                current, previous = key, current
        else:
            if args or not previous:
                parser.error('rollback takes no arguments and requires a previous release')
            current, previous = previous, None
        # Publish both selections together only after checking the destination.
        release = verified(root, current)
        pending = stage / state.name
        pending.write_text(json.dumps([current, previous]))
        pending.replace(state)
        print(release)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
