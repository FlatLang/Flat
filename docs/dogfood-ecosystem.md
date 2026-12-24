# Dogfood ecosystem: what can we build and run?

The [package inventory](dogfood-ecosystem-inventory.md) is a **plan, not a passing result**. It classifies one row per tracked `packages/*/flat.json`, exactly one directory deep. Package directories identify linked repositories: `Flat` and `Flat-Java-Compiler` both call themselves `Flat`. Nested fixtures and `Flat-Website/server` are not top-level packages.

## Reproduce from the repository root

Use Git and Python 3 in a clean checkout of the revision under review. The index selects paths; working-tree contents let you review pending changes. Stage new paths before regenerating. No downloads, builds or generated outputs are needed.

```sh
python3 -B tools/dogfood_ecosystem.py --check
python3 -B -m unittest discover -s tools -p test_dogfood_ecosystem.py
python3 -B tools/dogfood_ecosystem.py | python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin)["Flat-Parser"], indent=2))'
# After reviewing intentional changes:
python3 -B tools/dogfood_ecosystem.py --write
```

Default output is sorted JSON keyed by directory. `--check` compares the Markdown projection, not hashes of all inputs. `sources` preserves original URLs, refs and auxiliary targets; `dependencies` resolves each base source's direct FlatLang HTTPS, SSH and GitHub shorthand references to local directories. Unknown providers or refs require review. `closure` follows the root's main and selected test edges, then only providers' main edges, once per directory, excluding the root. This is not a build order. For example, Airship's `char-inspection-test` and Stability-Test's `browser` do not contribute to ordinary test closure.

Target overlays are listed separately (`overlays` in JSON), not unconditionally unioned into the base graph. ES6 can load JS overrides too; account for OS/runtime conditions, npm access and assets when planning runs. `master` and `latest` are declarations, not immutable pins. This graph does not infer implicit Core inputs, source imports, Maven transitives or actual runtime resolution.

## Ordinary acceptance is independent

Both [bootstrap](../packages/Airship/test/stage_bootstrap.py) and [full acceptance](../packages/Airship/test/dogfood_acceptance.py) currently require **eight** ordinary suites, including FuCli beyond the historical seven. The tests compare both lists independently. `required` means one of those eight; `provider` means one of 38 other packages reached by their base declarations, **not** a run of its own suite; `outside` means the remaining 26. Flat-Core, for example, is outside that explicit graph but still supplies production inputs. Nothing here changes the [acceptance procedure](dogfood-operator-runbook.md), adds a gate or replaces self-rebuilds, production workloads or evidence.

## Dispositions and actual targets

JSON `build` and `run` are repo-root argv arrays for separate operations; `null` means no run proposed. Use production Airship with workspace links, the Flat-written compiler and clean outputs. Serialize shared builds. Record failures and fresh generated execution separately. A tracked main and script do not establish meaningful assertions, service availability or compiler support.

- **suite** — 63 tracked test mains, including the eight required packages. Build the package's `test` source, then run its Node script. The tool checks the declared source pattern, entrypoint path and main signature and reads JS then ES6 script overrides. Airship uses `dist/test.js`, not the auxiliary toolchain suite. Datastruct needs explicit ES6 selection on run.
- **stability** — Stability-Test has no `main` source and defaults to JS. Select its ES6 Node test explicitly, not the separate browser/Selenium harness.
- **build-only** — Standard-Library has only `main`; MySQL and Svg advertise scripts but have neither a test main nor matching test files. Build the default library; do not count a stale `test.js` or `test.mjs` as execution.
- **legacy-maven** — Flat, Flat-Java-Compiler and the Flat-ES6, Flat-JS and Flat-Java writers declare Maven builds, not ordinary Flat suites. Keep these separate from self-hosting; never use them as fallback.

```sh
# Representative targets, not part of the inventory check
 airship --use-links -f packages/Flat-Parser install test --flatc-runtime flat -t es6 &&
 airship --use-links -f packages/Flat-Parser run test
 airship --use-links -f packages/Stability-Test install test --flatc-runtime flat -t es6 --runtime node &&
 airship --use-links -f packages/Stability-Test run test --target es6
 airship --use-links -f packages/Svg install --flatc-runtime flat -t es6
 mvn -f packages/Flat-ES6/pom.xml install
```
