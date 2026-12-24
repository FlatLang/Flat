# Private offline Airship and Flat compiler pair

This opt-in POSIX prototype needs Python 3, Node on `PATH` (tested with Node 20),
and a trusted pair. To package it locally, start with these generated files in
one workspace:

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
```

For a local build, run `python3 "$tool" "$pair" package "$PWD"` and record
the printed pin separately at trusted packaging time.

Alternatively, the [compiler workflow](../.github/workflows/flat-compiler-test.yml)
can export `flat-dev-pair-java-bootstrapped` after successful tests on a push to
`master` with `FLAT_EXPORT_DEV_PAIR=true`. This is for development only, not a
release or self-hosting evidence. Verify the origin (repository, revision and
workflow run) separately; a matching pin verifies bytes, not origin. Never
trust a run log alone. Skip `package`: extract only `airship.js` and `index.js`
directly into the new `$pair` directory. Node reads them without execute bits.

For either route, retrieve the expected pair pin from an independent trusted
record, not by hashing the incoming files or reading a pin shipped with them.
For example, with a trusted
one-line record in `PIN_FILE`:

```sh
pin=$(cat "$PIN_FILE")
release=$(python3 "$tool" "$root" install "$pin" "$pair/airship.js" "$pair/index.js")
test "${release##*/}" = "$pin"
```

`package` writes only `airship.js` and `index.js` to a new directory. It does
not activate them. `install` creates or updates a dedicated, user-owned private
root and prints the selected directory. Both install and repair require those
exact filenames in one directory with no other entries (even hidden files).
They compare the staged bytes to the required pin **before** executing the
probe or changing the selection. Extra entries also invalidate staged and
installed pairs. Keep a trusted backup outside the root for each pin.

The pin is lowercase hex SHA-256 of the concatenated **raw** SHA-256 digests
(Airship first, compiler second). It detects changed bytes, not authorship or
source revision. Packaging and installation execute the supplied code to
compile and run a tiny Flat program, then recheck the staged hashes. This is
neither a sandbox nor a compatibility guarantee. Trust the input files, Node,
the host, and any project scripts before running them.

## Use and recover

From a workspace with local dependencies and links prepared, run only after a
successful build: a failed compile can leave an older output in place.

```sh
python3 "$tool" "$root" airship --use-links -f packages/Interval install test -t es6 &&
python3 "$tool" "$root" airship --use-links -f packages/Interval run test
```

The wrapper verifies the selected pair and supplies `--flatc-runtime flat`
and its installed `--flatc-script`. Do not supply compiler overrides. Use
`python3 "$tool" "$root" flatc ...` for direct compiler arguments. Only the
pair is offline: packages may still need dependencies, other tools or network
access. The wrapper does not isolate ordinary commands from your environment.

For an upgrade, package into a fresh path and repeat install with its own
independently retained pin. A distinct upgrade keeps one previous selection. If the active pair
breaks and a previous selection exists, use `python3 "$tool" "$root" rollback`.
Rollback probes the previous pair and consumes that rollback slot. Old release
directories remain on disk; they are not a multi-step rollback history.

If B is damaged, roll back to healthy A. To try B again, repeat `install`
with B's saved pin and clean backup. This replaces the damaged inactive B
and keeps A available for rollback. Install refuses to displace a damaged
active pair. Retry an interrupted reinstall with the same pin and backup.

If there is **no previous selection**, set `pin` to the independently saved
pin of the sole current selection and `pair` to its matching backup:

```sh
python3 "$tool" "$root" repair "$pin" "$pair/airship.js" "$pair/index.js"
```

Repair requires both the recorded selection and the supplied bytes to match
that pin. Retry the same command after an interrupted repair. It cannot recover
lost selection metadata or replace a release with different bytes. If state
is lost or both selections are damaged, install a trusted backup into a fresh
private root using its independently retained pin. Keep the damaged root
separate until the new installation passes verification. Run only one writer at
a time; a competing update can fail rather than wait.
