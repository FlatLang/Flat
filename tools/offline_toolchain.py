"""Opt-in offline Node toolchain. Use a dedicated private directory, POSIX only.

python3 tools/offline_toolchain.py PAIR package WORKSPACE
python3 tools/offline_toolchain.py ROOT install PIN PAIR/airship.js PAIR/index.js  # repeat to upgrade
python3 tools/offline_toolchain.py ROOT airship help
python3 tools/offline_toolchain.py ROOT flatc ...
python3 tools/offline_toolchain.py ROOT rollback
python3 tools/offline_toolchain.py ROOT repair PIN PAIR/airship.js PAIR/index.js

Gate execution on a successful build: an older executable may still exist.
For a project with a test script, from the workspace root:

    python3 tools/offline_toolchain.py ROOT airship --use-links -f packages/Interval install test -t es6 &&
    python3 tools/offline_toolchain.py ROOT airship --use-links -f packages/Interval run test

The probe and edit-cycle test use a synthetic Flat-Core directory to suppress
implicit Core dependencies. They do not validate production Core or self-hosting.

Use a new PAIR path in a trusted private directory, separate from ROOT.
Package copies and executes existing generated JS from WORKSPACE, without
building or selecting a release. Keep the printed PIN separately for repair.
Use only trusted local files: the probe is not a sandbox.

PIN is the independently retained release directory name (SHA256 of the
concatenated raw Airship and compiler SHA256 digests). Repair only restores
that exact sole selection. Retry the same repair if interrupted.

Supply trusted local builds. Hashes detect subsequent damage, not provenance.
Only the pair is installed; normal Airship operations may still need dependencies.
Old releases are retained so a running command never loses its compiler.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import tempfile

ASSETS = ('airship.js', 'index.js')


def check_entries(directory):
    if (directory.is_symlink() or not directory.is_dir()
            or {p.name for p in directory.iterdir()} != set(ASSETS)):
        raise ValueError(f'expected only airship.js and index.js: {directory}')


def identity(directory):
    check_entries(directory)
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


def run_probe_airship(command, workspace, env):
    # Airship owns the compiler's separate POSIX group. subprocess.run(timeout=...)
    # kills Airship immediately, bypassing its TERM handler and 7s cleanup window.
    cancelled = None

    def cancel(signum, frame):
        nonlocal cancelled
        cancelled = signum
        if process is not None:
            raise InterruptedError(f'Airship probe interrupted by signal {signum}')

    process = None
    handlers = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            handlers[sig] = signal.signal(sig, cancel)
        process = subprocess.Popen(command, cwd=workspace, env=env, stdout=subprocess.DEVNULL,
                                   start_new_session=True)
        if cancelled is not None:
            cancel(cancelled, None)
        status = process.wait(timeout=20)
        if status:
            raise subprocess.CalledProcessError(status, command)
    finally:
        try:
            for sig in handlers:
                signal.signal(sig, signal.SIG_IGN)
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=1)
                    raise ValueError('Airship probe did not stop; compiler cleanup unconfirmed')
        finally:
            for sig, handler in handlers.items():
                signal.signal(sig, handler)


def probe(stage, release):
    # As in Airship's char_integration.py, the Flat-Core directory suppresses
    # the implicit Core dependency. This is a one-file smoke test, not Core.
    workspace = stage / 'workspace'
    package = workspace / 'packages/Flat-Core'
    source = package / 'src/app/Main.flat'
    source.parent.mkdir(parents=True)
    marker = secrets.token_hex(16)
    source.write_text("package app\nclass Main { public static main() { "
                      "external js { console.log('" + marker + "'); } } }\n")
    (package / 'flat.json').write_text(json.dumps({
        'name': 'Probe', 'version': '0.0.0', 'defaultTarget': 'es6',
        'sources': {'main': {'source': 'src', 'mainClass': 'app/Main',
                             'outFile': 'probe.js', 'dependencies': {}}}}))
    node = shutil.which('node')
    if not node:
        raise ValueError('Node is required')
    (workspace / 'node').symlink_to(Path(node).resolve())
    env = dict(HOME=workspace, FLAT_HOME=workspace / 'flat', TMPDIR=workspace, PATH=str(workspace))
    run_probe_airship(['node', release / 'airship.js', '--use-links', '-f', 'packages/Flat-Core',
                       '--flatc-runtime', 'flat', '--flatc-script', release / 'index.js',
                       'install', '-t', 'es6', '-r', 'node'], workspace, env)
    output = package / 'dist/es6/probe.js'
    if not output.is_file() or output.resolve() != workspace.resolve() / output.relative_to(workspace):
        raise ValueError('missing or redirected Flat probe output')
    with tempfile.TemporaryFile(dir=stage) as result:
        subprocess.run(['node', output], cwd=workspace, env=env, check=True,
                       timeout=5, stdout=result)
        result.seek(0)
        if result.read(len(marker) + 2) != (marker + '\n').encode():
            raise ValueError('generated Flat probe returned unexpected output')


def stage_pair(stage, args, pin=None):
    if pin is not None:
        pair = Path(args[0]).parent
        if tuple(map(Path, args)) != tuple(pair / name for name in ASSETS):
            raise ValueError('expected both assets from one pair directory')
        check_entries(pair)
    candidate = stage / 'candidate'
    candidate.mkdir()
    for source, name in zip(map(Path, args), ASSETS):
        if source.is_symlink() or not source.is_file():
            raise ValueError(f'expected a regular file: {source}')
        shutil.copyfile(source, candidate / name)
    key = identity(candidate)
    if pin is not None and pin != key:
        raise ValueError('pair does not match expected pin')
    probe(stage, candidate)
    verified_candidate = identity(candidate)
    if verified_candidate != key:
        raise ValueError('candidate changed during probe')
    return candidate, key


def package_pair(output, workspace):
    packages = workspace / 'packages'
    sources = (packages / 'Airship/dist/airship.js',
               packages / 'Flat-Compiler/dist/es6/index.js')
    if os.path.lexists(output):
        raise ValueError(f'output already exists: {output}')
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        candidate, pin = stage_pair(Path(tmp), sources)
        candidate.chmod(0o700)
        if os.path.lexists(output):
            raise ValueError(f'output already exists: {output}')
        candidate.rename(output)
        return pin


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('root', type=Path)
    parser.add_argument('command', choices=('package', 'install', 'repair', 'rollback', 'airship', 'flatc'))
    parser.add_argument('args', nargs=argparse.REMAINDER)
    options = parser.parse_args()
    root = options.root.absolute()
    command, args = options.command, options.args
    if command == 'package':
        if len(args) != 1:
            parser.error('package requires a workspace with generated JS assets')
        print(package_pair(root, Path(args[0])))
        return
    if command == 'install':
        if len(args) != 3 or not re.fullmatch('[0-9a-f]{64}', args[0]):
            parser.error('install requires an independent pin, airship.js and index.js')
        root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid():
        parser.error('expected a private directory owned by this user')
    state = root / 'releases.json'
    if command in ('airship', 'flatc'):
        current, _ = json.loads(state.read_text())
        release = verified(root, current)
        if command == 'airship':
            if any(arg.startswith('--flatc-') for arg in args):
                parser.error('compiler selection is fixed for this toolchain')
            args = [release / 'airship.js', '--flatc-runtime', 'flat', '--flatc-script',
                    release / 'index.js', *args]
        else:
            args = [release / 'index.js', *args]
        os.execvp('node', ['node', *args])

    # Lock a stable inode, not the state file we atomically replace.
    with (root / '.writer.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            print(update(root, state, Path(tmp), command, args))


def restore_pair(root, stage, args):
    candidate, key = stage_pair(stage, args[1:], args[0])
    release = root / key
    if release.is_symlink():
        raise ValueError('refusing redirected release')
    if release.exists():
        if not release.is_dir():
            raise ValueError('expected a release directory')
        try:
            return verified(root, key)
        except ValueError:
            # A retry can fill the gap between renames from the same pinned pair.
            release.rename(stage / 'damaged')
    candidate.rename(release)
    return verified(root, key)


def update(root, state, stage, command, args):
    has_state = state.exists()
    current, previous = json.loads(state.read_text()) if has_state else (None, None)
    if command == 'install':
        if has_state:
            verified(root, current)  # Don't displace a good backup with damaged files.
        key = restore_pair(root, stage, args).name
        if key != current:
            current, previous = key, current
    elif command == 'repair':
        if (len(args) != 3 or previous is not None or args[0] != current
                or not re.fullmatch('[0-9a-f]{64}', args[0])):
            raise ValueError('repair requires the sole selection pin and two local assets')
        return restore_pair(root, stage, args)
    else:
        if args or not previous:
            raise ValueError('rollback takes no arguments and requires a previous release')
        probe(stage, verified(root, previous))
        current, previous = previous, None
    # Publish both selections together only after checking the destination.
    release = verified(root, current)
    pending = stage / state.name
    pending.write_text(json.dumps([current, previous]))
    pending.replace(state)
    return release


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error)) from error
