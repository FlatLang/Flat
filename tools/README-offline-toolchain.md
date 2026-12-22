# Private offline Airship and Flat compiler pair

This opt-in POSIX helper needs Python 3, Node on `PATH`, and two trusted,
already generated files in one workspace:

- `packages/Airship/dist/airship.js`
- `packages/Flat-Compiler/dist/es6/index.js`

An Airship executable and `flatc.jar` are not substitutes. Nothing here builds
or downloads the tools, publishes a release, or changes the default compiler.

## Package and install

From the workspace root, choose a **new** private directory. Keep the backup
pair outside the installation root. Use a trusted parent and a local filesystem
with POSIX locking and rename semantics. Do not share write access.

```sh
set -eu
umask 077
tool="$PWD/tools/offline_toolchain.py"
private="$HOME/flat-private"
mkdir "$private"
pair="$private/pair-1"
root="$private/installed"
pin=$(python3 "$tool" "$pair" package "$PWD")
printf 'Retain this pin separately: %s\n' "$pin"
release=$(python3 "$tool" "$root" install "$pair/airship.js" "$pair/index.js")
test "${release##*/}" = "$pin"
```

`package` writes only `airship.js` and `index.js` to a new directory. It does
not activate them. `install` creates or updates a dedicated, user-owned private
root and prints the selected directory. The comparison above checks the
selection **after** activation; install does not accept an expected pin.
Stop on mismatch. Keep an independent record of the pin and a trusted backup
of those exact bytes for each release.

The pin is lowercase hex SHA-256 of the concatenated **raw** SHA-256 digests
(Airship first, compiler second). It detects changed bytes, not authorship or
source revision. Packaging and installation execute the supplied code to
compile and run a tiny Flat program, then recheck the staged hashes. This is
neither a sandbox nor a compatibility guarantee. Trust the input files, Node,
the host, and any project scripts before running them.

## Use and recover

From a workspace with local dependencies and links prepared, for example:

```sh
python3 "$tool" "$root" airship --use-links -f packages/Interval install test -t es6
python3 "$tool" "$root" airship --use-links -f packages/Interval run test
```

The wrapper verifies the selected pair and supplies `--flatc-runtime flat`
and its installed `--flatc-script`. Do not supply compiler overrides. Use
`python3 "$tool" "$root" flatc ...` for direct compiler arguments. Only the
pair is offline: packages may still need dependencies, other tools or network
access. The wrapper does not isolate ordinary commands from your environment.

For an upgrade, package into a fresh path, repeat install, and compare the
new pin. A distinct upgrade keeps one previous selection. If the active pair
breaks and a previous selection exists, use `python3 "$tool" "$root" rollback`.
Rollback probes the previous pair and consumes that rollback slot. Old release
directories remain on disk; they are not a multi-step rollback history.

If there is **no previous selection**, set `pin` to the independently saved
pin of the sole current selection and `pair` to its matching backup:

```sh
python3 "$tool" "$root" repair "$pin" "$pair/airship.js" "$pair/index.js"
```

Repair requires both the recorded selection and the supplied bytes to match
that pin. Retry the same command after an interrupted repair. It cannot recover
lost selection metadata or replace a release with different bytes. If state
is lost, use a fresh private root with trusted assets. Run only one writer at
a time; a competing update can fail rather than wait.
