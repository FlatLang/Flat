# ES6 developer loop: build, run, break, repair

Start at the root of a clean checkout in a POSIX shell. This loop uses the public Airship CLI to compile one scratch package with the Flat-written compiler, then runs its JavaScript with Node.

**Bring the tools first.** You need `node` on `PATH`, a compatible generated Airship script and an independently built ES6 `flatc` script, with their runtime dependencies available. Set `AIRSHIP_JS` and `FLATC_JS` to their absolute paths outside the scratch package. A checkout alone does not supply these executables. If you lack them, stop at the [bootstrap prerequisites](../README.md#full-dogfooding-acceptance); `--flatc-runtime flat` does not bootstrap a compiler or fall back to Java. The example uses the real implicit Core and needs its dependency closure available to Airship.

The generated Airship must recognize `--flatc-script`. If it prints `Invalid CLI argument: '--flatc-script'`, it has stopped before invoking the compiler. Select a compatible Airship build; rebuilding the app or removing the flag does not verify the selected compiler.

## Install and run

Create a new directory **under `packages/`** so `--use-links` can resolve workspace packages. Use the same shell for all steps.

```sh
app=$(mktemp -d "$PWD/packages/dogfood.XXXXXX")
mkdir "$app/src"
cat > "$app/flat.json" <<'JSON'
{
  "name": "Dogfood", "version": "0.0.0", "defaultTarget": "es6",
  "sources": {"main": {"source": "src", "mainClass": "app/Main", "outFile": "index.js"}},
  "scripts": {"main": "node dist/es6/index.js"}
}
JSON
cat > "$app/src/Main.flat" <<'FLAT'
package app
class Main {
    public static main() { external js { console.log('one'); } }
}
FLAT
ship() {
    node "${AIRSHIP_JS:?set AIRSHIP_JS}" --use-links -f "$app" \
        --flatc-runtime flat --flatc-script "${FLATC_JS:?set FLATC_JS}" \
        -t es6 -r node "$@"
}
ship install main && ship run main
```

`install main` builds the named source into `$app/dist/es6/index.js`; `run main` invokes the manifest script. Look for `one` from the program. If install fails, inspect the first dependency or compiler diagnostic before trying to run anything.

## What an unchanged install saves

An `exact-hit` means the compiler verified the inputs, configuration and existing output and reused the whole package result. After a source edit, `closure-changed` means it builds the package again. For example, a report of 65 unchanged files and one changed file describes the input comparison. The compiler still lexes and parses all 66 files.

For local development, try Node 24 if you have memory headroom. In two paired runs of the Flat compiler (`2a4ffba56`) on macOS arm64, a one-line edit to an app using 65 Core files averaged 58 CPU seconds on Node 24.18.0 versus 84 on Node 20.20.2. Average peak memory rose from 186 to 286 MiB. Both runtimes emitted identical JavaScript for each source version. These are direct compiler measurements, not Airship timings or a minimum Node version. Keep the Node version fixed when comparing repeated installs: changing it invalidates the previous result.

A separate Airship comparison (`c32671bb8`, macOS arm64) timed `install main` followed by `run main` for a Flat invoice calculation with 65 Core sources. Two edits changed the unit count and expected total together, alternating which runtime went first. Node 24.18.0 averaged 329 seconds from edit through execution versus 390 on Node 20.20.2. Peak install memory averaged 285 versus 187 MiB. Both edits rebuilt the whole package without Java and emitted byte-identical JavaScript across runtimes. With only two pairs, treat the timings as a local comparison, not a guaranteed speedup.

## Optional: speed up repeated local installs

On Node 22.1 or newer, you can reuse Node’s compiled JavaScript for Airship and the compiler. After the first successful build, use a private directory for this session and toolchain pair. Run this in the same shell as `ship`:

```sh
cache=$(mktemp -d "${TMPDIR:-/tmp}/flat-node.XXXXXX") &&
    NODE_COMPILE_CACHE="$cache" ship install main && ship run main
```

For subsequent edits, repeat only the second line. The first cached launch can be slower. This cache reduces startup work; it does not replace Flat’s source checks or make a changed build an exact hit. Use only trusted tools and projects, never share the directory, and discard it when finished. Use the original uncached commands on Node 20 and for cold or acceptance runs.

## Edit, break, fix

1. Edit `$app/src/Main.flat`: change `'one'` to `'two'`. Repeat `ship install main && ship run main`; expect `two`.
2. Save that working source (`cp "$app/src/Main.flat" "$app/Main.good"`). Replace the contents of `src/Main.flat` in the scratch package with `not valid Flat syntax`. Run `ship install main`; expect a diagnostic and nonzero exit. A previous `index.js` can remain on disk. Running it would test the **old** program, not the broken edit.
3. Restore with `cp "$app/Main.good" "$app/src/Main.flat"`, then repeat `ship install main && ship run main`; expect `two` again. Discard only the scratch directory when done.

These are expected observations, not a full-build acceptance result. A failure while compiling Core can precede compilation of your edit; do not replace Core with a trimmed fixture to call the loop successful. The [Airship toolchain test](../packages/Airship/src/flat/airship/AirshipToolchain_Test.flat) owns the public install/run and failed-install cases; the [CLI tests](../packages/Flat-Compiler/src/flat/compiler/CompilerCli_Test.flat) cover editing source and preserving prior output on failure.
