# FlatLang Monorepo

This repository is the FlatLang package monorepo.

All Flat packages in the local FlatLang workspace are organized under `packages/`.

## Layout

- `packages/Flat` - legacy Flat compiler package (this repo's original contents)
- `packages/*` - all other Flat packages imported as git subtrees

## Subtree Updates

Each package is tracked from its `master` branch and can be updated with:

```bash
git subtree pull --prefix packages/<PackageName> <repository> master
```

## Full dogfooding acceptance

Full dogfooding means ordinary Airship install/test/run workflows build and execute real production ES6/Node packages, including Airship and the Flat-written compiler themselves—not source-trimmed fixtures. Targeted, reviewed Core null-safety migrations at affected calls are permitted; this is the only exception to unchanged-production-Core acceptance. Strict nullable conversion policy remains unchanged: no global relaxation, trimmed substitutes, hidden Java fallback, or hand-appended generated entrypoint calls. Each migration requires valid/invalid cases and generated runtime evidence. An explicitly identified Java bootstrap seed is not self-hosting acceptance.

### Required suites and commands

Bootstrap (`stage_bootstrap.py:REQUIRED_SUITES`) and production acceptance
(`dogfood_acceptance.py:SUITES`) require the same eight ordinary package suites:

- `Airship`
- `Flat-Project-Loading`
- `Flat-Parser`
- `Flat-Name-Binding`
- `Flat-Bound-IR`
- `Flat-ES6-Bound-Writer`
- `Flat-Compiler`
- `FuCli`

FuCli requires its own `install test` and `run test` evidence. Building it as a
dependency does not count. The guarded `airship-toolchain` and `core-lr` workloads
are additional requirements, not ordinary suites or substitutes. This inventory
is not a pass report. The earlier inventory predates FuCli's inclusion (canonical
session `be12989b-866f-45c8-9ccf-96b55d08e7e2`, event 561).

From the repository root, substitute each package name and serialize builds that share generated outputs:

```sh
airship --use-links -f packages/<Package> install test -t es6 &&
airship --use-links -f packages/<Package> run test
```

For stages 1 and 2, set `COMPILER_SEED` to the immutable copy of the previous
stage's generated compiler. The harness uses the current stage's newly built
Airship for both commands:

```sh
airship --use-links -f packages/<Package> --flatc-runtime flat install test -t es6 --flatc-script "$COMPILER_SEED" &&
airship --use-links -f packages/<Package> --flatc-runtime flat run test -t es6
```

Use the built production Airship executable for its self-rebuild gate, as in [airship-build.yml](.github/workflows/airship-build.yml). Record source revision/dirty-input hashes, compiler and Airship identities, exact commands, exit status and generated execution assertions. Missing Flat artifacts must fail visibly, not trigger a Java fallback; stale generated files cannot establish a pass.

### Fail-closed full acceptance automation (source-ready, unverified)

`packages/Airship/test/dogfood_acceptance.py` composes the existing F-owned
`stage_bootstrap.py` CLI; it does not implement another bootstrap, process guard,
compiler API, or Java fallback. The bootstrap retains `sources.json`,
`stageN/manifest.json`, stage workspaces and `acceptance.json`. Its schema-2
stage receipts identify explicit runtime/compiler selection, runner/compiler
hashes and generated products. The aggregator checks all three stages, all eight
ordinary suites (install and run) and the three retained products: compiler `index.js`, Airship
`airship.js`, and compiler `production-driver.js`, including exact stage1/stage2
product equality.
A passed bootstrap alone is **not** full production acceptance.

After the verification wave is authorized, provision independently reviewed seed
inputs and run the existing bootstrap interface:

```sh
python3 -B packages/Airship/test/stage_bootstrap.py \
  --repo "$PWD" --output "$STAGES" --seeds "$SEEDS" \
  --review "$REVIEW" --review-sha256 "$REVIEW_SHA256"
```

Then execute production acceptance workloads using those generated tools and
retain their evidence. Validate the complete evidence without rebuilding tools:

```sh
python3 -B packages/Airship/test/dogfood_acceptance.py \
  --repo "$PWD" --output "$NEW_OUTPUT" --bootstrap-output "$STAGES" \
  --seeds "$SEEDS" --review "$REVIEW" --review-sha256 "$REVIEW_SHA256" \
  --evidence "$PRODUCTION_EVIDENCE" --evidence-sha256 "$EVIDENCE_SHA256" \
  --scaling-plan "$SCALING_PLAN" --scaling-plan-sha256 "$SCALING_PLAN_SHA256"
```

Outputs must be new directories outside the checkout. Omitting
`--bootstrap-output` runs the existing bootstrap first; evidence must still match
its source and generated tool hashes. The independent evidence digest comes from
review/provisioning, not an automatically trusted digest of arbitrary local files.
The current source inventory must equal the retained bootstrap inventory.

The supplemental **aggregator-local schema 1** is not a new required E/F public
API. It is an integration envelope for actual producer observations; producer
adapters and provisioning remain pending. Its fields are:

- `schema: 1`, `status: "passed"`, `source_manifest_sha256` (hash of bootstrap
  `sources.json`), `tools` (exact stage2 `products` map), `options` (including
  `target: "es6"`, `flatc_runtime: "flat"`), `options_sha256` (canonical JSON,
  sorted keys, compact separators), and `dependencies` (source-relative hashes,
  including package manifests; entries must match bootstrap sources).
- `core`: an execution record with `package: "Flat-Core"`,
  `production_inputs: true`, and the observed `Double.equals(Object)` assertion.
- `suites` maps exactly the eight ordinary package names above to execution records.
- `incremental`: `cold`, `warm`, `changed`, `removed` records each contain
  `sources`, canonical `source_manifest_sha256`, matching `tools`, `dependencies`,
  `options_sha256`, and separate `incremental`/`clean` execution records. Output
  and diagnostic hashes must agree pairwise. Warm requires observed
  `reused_cache: true`; changed requires changed bytes; removed requires a strict
  source subset. This does not claim arbitrary source removals must be valid:
  producers must choose a valid removable input and prove stale-output removal.
- `schedules`: bounded execution records with integer `concurrency`,
  `completion_order` and `controlled: true`; serial and parallel (>1) plus
  forward/reverse controlled schedules must produce identical observable output.
- `lifecycle`: execution record with observed `backpressure`, `capacity_limit`,
  `bounded_in_flight`, `unrelated_progress`, `failure_isolation`,
  `cancellation_observed`, `children_reaped`, `temporary_outputs_removed` all true.

Every execution record contains exact `argv`, integer `exit_status: 0`, nonempty
observed `assertions`, integer `java_invocations: 0`, and file references for
`log`, `diagnostics`, `subprocess_journal`, plus `artifacts` keyed by stable
semantic output name. A file reference is `{ "path": "relative/file", "sha256":
"64-lowercase-hex-digest" }`; files are retained relative to the evidence receipt,
without symlinks/path escapes. Admission journals use the existing guard's JSONL
`decision`, `command`, `args` records; rejected subprocesses and Java invocations
fail even if the caller caught them. Artifact/diagnostic equality is by hashes,
not scenario-directory names. Logs and hashes bind trusted-producer observations;
the validator cannot independently prove assertions merely because a receipt says
true. Review must inspect those observations and ensure no trimmed inputs or
hand-appended entrypoints. No producer receipt or adapter is fabricated here.

`.github/workflows/full-dogfood-acceptance.yml` separates owning bootstrap/receipt
regressions from the explicitly dispatched gate on a protected, provisioned
`flat-dogfood` runner. It now builds **fresh** stage0/1/2 outputs in the dispatched
run; `bootstrap_output` is a new, nonexistent absolute directory, not a reusable
completed receipt. Missing prerequisites fail the dispatch result, never silently
skip to acceptance. PR/push runs explicitly report **production NOT REQUESTED**;
they do not execute PR code on the protected runner. Provisioning approval,
workflow syntax, regression execution and production execution are all
**IMPLEMENTED UNVALIDATED in swarm-1026**; no current-wave pass is claimed.

Validation commands for the later verification wave (not evidence of a pass):

```sh
python3 -B -m unittest discover -s packages/Airship/test -p test_dogfood_acceptance.py
python3 -B -m unittest discover -s packages/Airship/test -p test_stage_bootstrap.py
git diff --check
```

The acceptance harness adds only bounded receipt metadata materialization
(8 MiB per JSON receipt, 100,000 manifest entries, 32 schedules); file digests are
streamed. Stage completion and final evidence comparison are explicit offline
acceptance barriers, not production compiler dataflow barriers. No production
package dependency or responsibility moves.

### Executing supplemental production workloads (source-ready, unverified)

The harness now has a real producer mode. It copies the complete verified source
snapshot into isolated ordinary package workspaces, pins generated **stage2**
Airship/compiler inputs and the existing F-owned subprocess guard, and invokes
public Airship `install test` / `run test` for **Flat-Core**. It requires the run
to launch the newly installed generated `test.js`, records exact commands/logs
and admission hashes, and inventories all package outputs (including stale ones).
No source-trimmed replacement or hand-appended entrypoint is used.

After verification is authorized:

```sh
python3 -B packages/Airship/test/dogfood_acceptance.py --produce \
  --repo "$PWD" --output "$NEW_PRODUCTION_OUTPUT" --bootstrap-output "$STAGES" \
  --seeds "$SEEDS" --review "$REVIEW" --review-sha256 "$REVIEW_SHA256" \
  --changed-input "$REVIEWED_CORE_SOURCE" --removed-input "$REVIEWED_REMOVABLE_CORE_SOURCE" \
  --scaling-plan "$SCALING_PLAN" --scaling-plan-sha256 "$SCALING_PLAN_SHA256"
```

For both production commands above, provision `SCALING_PLAN` and its independently
reviewed `SCALING_PLAN_SHA256` before execution. The plan must bind the exact
bootstrap `sources.json` digest and the actual BSD/GNU timer path, kind and hash;
its archived digest alone is not an independent review anchor.

`--changed-input` and `--removed-input` are existing `packages/Flat-Core/src/`
files, not suite entrypoints. Review must select a valid independently removable
input; an invalid removal fails the command rather than skipping it. The producer
compares cold, repeated-install, changed-byte (appended comment), and removed-input
retained-output builds against independent clean builds with exactly equal input
inventories. All generated artifact hashes must match. This proves only those
measured comparisons, **not persistent incremental cache reuse** or structured
diagnostic equivalence. It also replays an actually admitted compiler invocation
with the documented `-threads 1` and `-threads 2`, comparing generated artifacts;
this does not prove overlap or a controlled completion schedule.

Producer mode installs/runs all eight required suites (including FuCli) again with the immutable generated
stage2 tools (bootstrap stage2 itself used stage1 compiler inputs), retaining each
workload's commands and artifacts. It includes the real Flat-Compiler suite and
new controlled lifecycle tests when registered. It extracts bounded standalone
`CompilerEvidence.render` JSON lines (`schema: "flat.compiler.session.v1"`) from
actual retained command logs, validates terminal counts/cleanup/reuse fields, and
records observed sessions without inventing scenario identities. No emitted
records is an explicit blocker; asserted test success is not translated into
fabricated backpressure or cancellation counters. CLI emission and stable
lifecycle scenario labels remain integration needs at this point.

Producer `production-evidence.json` uses schema 2, records actual observations and
explicit unavailable values (`summary`, `reuse_observed`, controlled order/read
peaks). It always remains **blocked/nonzero for full acceptance** with current
contracts. Missing public contracts found in current source:

- `Compiler.compile`/`compilePackageSnapshots` and `CompilationSummary` support
  bounded in-process sessions, but `CompilerCli` does not export summary JSON.
- `CompilerPackageReuse` is bounded in-process whole-package reuse; a new CLI
  process cannot share it. There is no persistent ordinary-Airship incremental
  cache contract. A repeated install is not labeled a cache hit.
- `-threads N` controls source-read admission only; Airship does not forward it,
  and CLI exposes no controlled/reversed executor gates.
- `CompilerSession` exposes cancellation, backpressure and cleanup to attached
  in-process observers, not through a CLI evidence bridge. Killing a Node process
  cannot substitute for observing compiler-owned cancellation/cleanup.

Until real bridges exist, even a complete hand-authored schema-1 envelope cannot
produce a passing aggregate receipt. The protected workflow executes producer
mode first, retains failures/blocked evidence, and cannot silently pass the missing
gates. Tests include mocked orchestration (no real subprocesses), output-inventory
stale-file detection and mutation path admission; these tests are not production
evidence and have not been run in this source-first wave.

Current integration update: E now emits `flat.compiler.session.v1` and
`flat.compiler.incremental.v1` from the CLI. The producer parses persistent
`scope: "persistent-cli-package"` records, verifies actual executing compiler
SHA-256, and observes cold/exact-hit/changedSources/removedSources directly.
Persistent `.flat-incremental.json` files remain retained with hashes separately
from program-artifact comparison because they contain physical source identities.
Read-concurrency probes run after the incremental scenarios, so their thread
options cannot accidentally invalidate the warm-hit measurement. The older
contract-gap notes below describe the initial inspection; persistent CLI emission
is no longer missing. Structured diagnostic equivalence and labeled controlled
lifecycle observations remain outstanding.

Scoped Python verification: `python3 -B -m unittest discover -s
packages/Airship/test -p test_dogfood_acceptance.py` passed **22 tests**; the scoped
`git diff --check` also passed. These are receipt/mocked producer checks only;
no production compiler, Core, ordinary suite, or self-host acceptance was executed.

## Current structured diagnostic/lifecycle integration

CLI now prints real terminal/session and persistent-cache records. For diagnostic
comparison the producer can prove **empty** diagnostic lists only when every
admitted compiler invocation has a noncancelled terminal session with
`diagnosticCount == 0`. Missing session output and persistent-hit output are not
silently interpreted as empty. Nonempty diagnostics remain blocked: presentation
`flatc: ...` strings cannot safely reconstruct semantic codes and end ranges.

The H comparator contract preserves ordered `{code,message,source,range}` records,
normalizes only the known workspace prefix in `source`, and retains message/code
and all `startLine/startColumn/endLine/endColumn/startTokenIndex/endTokenIndex`
values (or explicit null range). An actual E producer still must emit a versioned
complete/count-marked diagnostic batch from domain diagnostics; comparator unit
fixtures are not a producer. G lifecycle tests currently assert real controlled
transitions but need labeled rendered summaries and measured gate counters in the
retained log before H can associate observations with controlled scenarios.

Latest producer mapping: actual `flat.compiler.diagnostics.v1` batches are now
parsed with `revision` bound to an emitted persistent `inputFingerprint`, explicit
`complete`, and ordered semantic records. Warm empty batches are accepted only
when that actual complete record exists. Actual `flat.compiler.lifecycle.v1`
measurements are parsed with nullable measurements preserved, bounded capacities
checked, entered/settled and terminal cleanup counters validated. Their explicit
`unobserved: ["children_reaped", "temporary_outputs_removed"]` is required; memory
scenario results cannot close guarded subprocess/filesystem cleanup gates. The
receipt retains those as null until the subprocess harness supplies observations.
All parsed measurements remain linked to retained command logs, stage2 tool
hashes and the complete production source manifest. **26 scoped Python tests
passed**; no production execution has been performed.

The producer now invokes F's actual `observe_subprocess_cleanup` capability
scenario separately and validates its `subprocess-cleanup.json` plus retained
cancel/timeout logs and interpreter/harness hashes. This evidence remains
`watchdog-fixture-only`, `production_compiler_executed: false`, and cannot satisfy
production lifecycle gates. Negative tests reject scope promotion, incomplete
process-group observations and changed logs. **27 scoped Python tests passed**.
The supplied retained watchdog receipt was also parsed successfully (SHA-256
`eaf418556d74207dc14da7a8af6d6ff4b49c9635415a6799d3b617a2a87e951c`);
this validates fixture capability provenance only, not production cancellation.

### Product acceptance matrix

| Gate                                          | Required evidence                                                                                                                                                                                                                                                                                                |
| --------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Real production packages and Core null safety | Fresh results for all eight ordinary suites plus ordinary package install/test/run through the public CLI, not source-trimmed fixtures. Execute normal generated Node artifacts against production Char, nonempty String, collections and runtime dependencies; only targeted, reviewed Core null-safety migrations are permitted. |
| Language closure                              | Valid/invalid syntax and ranges, deterministic declarations/imports, type/overload checks, lowering, ES6 emission and generated execution for required production features; include neighboring-feature interactions. Parsing alone is syntax support.                                                           |
| String evaluation order                       | Production String concatenation must log exactly `LR`, evaluate each side once and assert exact contents for declared+declared, native+declared and declared+native. The recovered historical requirement was a C regression; ES6 needs its own execution evidence.                                              |
| Self-hosting and bootstrap                    | Airship and the compiler rebuild with the Flat-written compiler; isolated stages identify seed/tool inputs and compare reproducible artifacts. Ordinary development requires no Java. **Full acceptance unverified.**                                                                                            |
| Bounded scaling and determinism               | Concurrency 1 and greater than 1 yield identical diagnostics/artifacts; controlled schedules prove capacity/backpressure, unrelated progress, scoped failure, cancellation and cleanup. Document every barrier/materialization boundary. **Full acceptance unverified.**                                         |
| Incremental builds                            | Source/options/dependency/tool fingerprints drive invalidation; changed, unchanged and removed inputs produce correct results; cold/warm builds agree without stale artifacts. **Full acceptance unverified.**                                                                                                   |
| CI                                            | Clean bootstrap, package execution, self-host rebuild and deterministic/incremental checks run with explicit runtime selection and artifact provenance. Existing Java-seeded workflows are not proof of Java-free acceptance. **Full acceptance unverified.**                                                    |

### Source-backed coverage, not completion claims

The reported 413 Name-Binding and 31 harness results are narrow validation, not full production self-hosting acceptance. The return-ternary reference rule is scoped to return expressions: compatible reference/generic value and null branches, including reversed/nested ternaries, retain conditional evaluation and source ranges. It does not permit nullable-to-nonnullable conversion in direct returns, local assignments, call arguments or defaults, nor admit scalar/null or incompatible-reference branches. Direct nullable conversions remain strict. See [binding cases](packages/Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveClassPartitionBinder_Test.flat) and [generated execution cases](packages/Flat-Compiler/src/flat/compiler/CompilerPackage_Test.flat).

| Null-safety acceptance  | Required matrix                                                                                                                                                                                                                                                                          |
| ----------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Return ternary          | Valid reference/generic value-or-null returns, both branch orders and nesting; reject scalar/null, unrelated references and uses outside the scoped return rule. Execute null/value paths with each condition and selected branch evaluated once.                                        |
| Targeted Core migration | Review each affected call against the unchanged strict policy; cover valid nonnull/null-handled paths and invalid direct nullable conversions, then execute production-shaped behavior without source trimming.                                                                          |
| Safe-null callback      | Reduced Node trace: `Rnull` skips argument effects and method entry; `RAPtrue` and `RAPfalse` check once-only receiver, argument and method effects with a captured comparison. Callback allocation and incompatible callback rejection remain open. |

[CompilerPackage_Test.flat](packages/Flat-Compiler/src/flat/compiler/CompilerPackage_Test.flat) contains Airship-to-Flat-to-Node, production Char/String, concatenation-order, provider-order and namespace acceptance cases. [CompilerCli_Test.flat](packages/Flat-Compiler/src/flat/compiler/CompilerCli_Test.flat) covers production Char/nonempty String and normal executable entrypoints. Test presence is not a fresh passing result or proof of the entire production closure.

The feature table below distinguishes parser-only scalar-native storage, qualified/nested field types and postfix `$` from reduced semantic/generated-execution slices for native storage clearing and condition guards. Control-flow coverage is likewise scoped, not general language completion. Required closure extends through imports, receivers/properties, generics/nullability, native representation, callbacks/async, control flow/exceptions and target overlays; each needs owning-layer tests and generated execution before promotion to implemented coverage. Consult current sources and validation results rather than treating an individual failing probe as a permanent blocker.

## Language coverage

Coverage below describes source-authored slices, not current-wave executed tests or full language-feature/self-hosting completion. Product acceptance requires the separate gates below. All swarm-1026 additions are **IMPLEMENTED UNVALIDATED** until the coordinator opens and completes the later validation barrier.

### Finish-1028 delivery CI (T7: SOURCE-READY, UNVALIDATED)

The initial seven-lane implementation wave performed no verification. The
coordinator has now opened the all7 integration barrier. T7 offline workflow
YAML/shell/embedded-Python checks are recorded in `integrationT7.md`; they do not
prove compilation, generated runtime, stage execution, scaling or CI acceptance.
Earlier historical suite counts do not validate current source.

Current source has separate mandatory workloads, not replacements for suites:

| Contract                    | Current CI coverage                                                                                                              | Remaining prerequisite                                                                                                                 |
| --------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| Eight ordinary suites       | Each [required package](#required-suites-and-commands) runs `test` after builds of the compiler, production driver and Airship               | Actual fresh runs and three-product stage equality unobserved                                                                          |
| Generated Airship toolchain | `sources.toolchain-test` -> `AirshipToolchain_TestSuite` -> `dist/es6/toolchain-test.js`; separate from Airship_TestSuite        | Current `stage_public_workloads` and producer both run guarded `airship-toolchain` in separate fresh workspaces; execution UNVALIDATED |
| Full Core workload          | `Flat-Core/workloads/ProductionCoreWorkload.flat`, public name `core-lr`, plus independent char_integration test                 | Current stage and producer public workload paths compile/execute this separately; execution UNVALIDATED                                |
| Scaling                     | Producer measures real ordinary builds with generated driver and pinned timer/plan; hosted CI includes `test_dogfood_scaling.py` | L23 ceilings are proposals only; final source binding, actual timer hash and independent review/hash required                          |

The protected workflow now requires `validate_bootstrap(..., require_public=True)`
before production using the externally supplied `review_sha256`; both direct
bootstrap calls and current producer validation pass `REVIEW_SHA256` from the
independently pinned dispatch manifest. Current `validate_bootstrap_chain`
reconstructs the reviewed seed bundle, exact three-stage manifest references,
prerequisite/command order, selected previous-stage tools, subprocess settlement
sidecars, Java exclusion and product equality. The review digest is never inferred
from the receipt under validation. Independently pinned scaling validation applies
to both supplemental and current producer receipts, and a fresh `validate_production_evidence` verdict
with `status=passed` and `full_acceptance=true`. It never infers a pass from output
directory presence or a status label alone. The final hosted summary derives
`delivery_complete` from successful prerequisite jobs and the explicit terminal
output, not a hardcoded historical gap/pass. No dispatch has been performed here.

`toolchain-test` requires `AIRSHIP_TEST_FLATC_SCRIPT` naming the selected immutable
generated compiler. Current harness code owns exact fixture admission, source and
artifact identities and expected-negative exit observations. Do not replace it
with unguarded shell execution or append it as an ordinary package suite. Current
stage implementation runs public workloads alongside every stage, retaining
three stage products and all eight ordinary suites. Producer repeats both
public workloads with stage2 tools in independent workspaces. Compiler/driver,
Airship, source snapshots, HOME/FLAT_HOME, logs and subprocess policies remain
scenario-local; no shared generated output is reused as acceptance authority.

Seed provisioning loads the exact six-entry reviewed bundle using the external
review digest and retains both reviewed and resolved seed paths plus hashes. Seed
path resolution follows the owning loader; no PATH substitution or arbitrary
artifact discovery is performed. Node/Git/Java require executable permission;
Airship JS and both jars require nonempty reviewed bytes, not executable mode.
Provisioning also admits the scaling plan via bounded independently pinned JSON
and checks its canonical nonlinked executable BSD/GNU timer and reviewed hash
before any expensive stages; final plan/source binding is checked only against
the new stage snapshot. Seed or timer failure is a retained provisioning error,
not authority to pick another binary. A review digest authenticates the selected
review bytes, not the reviewer's honesty; protected approval must establish that
independent trust. No restored external input is assumed.

#### Operator inputs before production dispatch

1. Freeze/review the exact delivery commit and full package source manifest. Seed
   review `source_revision` records seed-producer provenance, not approval of this
   delivery source. Protected environment approval must separately bind current
   commit and local inputs.
2. Provision independently reviewed Node/Git/Java executables, bootstrap Airship
   JS, `flatc.jar` and `flat-es6.jar`, with exact absolute paths/hashes. Supply the
   seed manifest, review receipt binding its digest and provenance, and independent
   expected review SHA-256. No latest release or historical pass is trusted here.
3. Select reviewed existing real Core changed/removable paths. Prove removal is
   independently valid and preserves suite entrypoints; no removable default is
   invented. Invalid removal fails.
4. Review `flat.dogfood.scaling-plan.v1` against final `sources.json` digest with
   3–8 distinct real package tiers, positive `min_sources`, `min_source_bytes`,
   `max_rss_bytes`, `max_retained_sources`, `max_retained_source_bytes`, material
   input growth >=2, explicit RSS growth numerator/denominator, and actual absolute
   BSD/GNU timer path/kind/hash. L23 Project-Loading/Core/Parser floors and budgets
   are **unapproved proposals**, not admitted dependency inventories. Read retention
   measures the source-read window, not semantic heap. Independently pin the plan
   hash before measurement; do not inflate ceilings from failed measurements.
5. Supply independent supplemental evidence/references for exact sources/products
   with independently reviewed expected hash. CI now binds **both** producer and
   supplemental archived scaling plans to dispatch `scaling_plan_sha256` and the
   fresh source manifest; self-supplied hashes alone cannot close that gate.
   Current producer and supplemental CLI validation both receive the independent
   scaling-plan hash; archived plan hashes alone are not independent review anchors.
6. Provision offline local Git origin/dependencies, canonical fresh bootstrap
   parent, disjoint dedicated output/evidence trees, protected ephemeral POSIX
   runner/environment, disk/artifact quotas and retention policy. GitHub limits
   workflow_dispatch to ten inputs. This workflow now uses only two:
   `dispatch_manifest` and independent `dispatch_manifest_sha256`. The manifest
   carries every original configuration value; no review is synthesized in CI.

The former external `/Users/braden/Flat-dogfood-evidence/swarm-1026` tree was
reported lost. No seed bundle, independent review, timer digest, scaling plan,
supplemental evidence/reference tree, or accepted workspace is recovered or trusted
from that locator. Operators must supply **newly located and independently
reviewed** exact files/hashes named above plus the independently pinned dispatch
manifest. No runnable example with dummy trusted hashes is provided. This is a
missing-external-input prerequisite, not authorization to synthesize approval.

No current-wave production execution or CI dispatch was performed. Post-barrier
integration performed offline workflow syntax review only. Historical evidence
remains historical; current source readiness is not completion.

### CI/completion coverage matrix (T7, NOT RUN this wave)

| Gate                            | Source contract / required evidence                                                                                                                                                                                                | Current-wave status                                      |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------- |
| Owning bootstrap regressions    | `test_stage_bootstrap.py`; Node subprocess guard/lifecycle fixtures; no production acceptance claim                                                                                                                                | Wired, NOT RUN                                           |
| Receipt/CLI failure propagation | `test_dogfood_acceptance.py` plus workflow-authored mocked producer cases for blocked/unknown/running/failed/unsupported/missing status and exceptions                                                                             | Authored/wired, NOT RUN                                  |
| Public workload regressions     | `test_public_acceptance_contracts.py`: separate stage workloads, exact source-group/compiler selection and expected-negative fixture evidence                                                                                      | Wired, NOT RUN                                           |
| Clean bootstrap                 | Reviewed seed manifest + independently pinned review; fresh snapshots, guarded stage0 Java seed, Java-free stage1/2; retained commands for all eight ordinary suites, public toolchain/Core workloads, source/tool hashes and three-product equality | Wired, NOT RUN                                           |
| Stage2 production               | Fresh accepted bootstrap and exact dispatched revision; independently pinned source-bound scaling plan/timer; real Core install/run and incremental probes                                                                         | Wired, NOT RUN; unsupported producer contracts must fail |
| Full completion evidence        | Independently reviewed supplemental evidence and referenced files plus producer success; exact prerequisite outcomes and artifact upload success                                                                                   | NOT ACCEPTED; absent/unknown is not success              |

The protected job keeps fresh bootstrap and production steps on the **same**
ephemeral runner because seed paths, immutable snapshots and subprocess admissions
are local identities. Its explicit step order is owning harness job -> pinned
dispatch admission -> provisioning and seed preflight -> clean guarded bootstrap
with public workloads -> strict public-stage/source/scaling-timer admission ->
production -> plan binding + supplemental/current producer validation -> retention. The always-run hosted
`acceptance-result` job rejects skipped, failed or missing prerequisites on a
dispatch, including a missing `full_acceptance` output. No package production
scheduling barrier is introduced.

Dispatch accepts only `dispatch_manifest` (canonical absolute local regular file)
and independent `dispatch_manifest_sha256`. The exact UTF-8 JSON bytes must be
independently reviewed and SHA-256 pinned before dispatch; maximum 64 KiB,
no duplicate/unknown/missing keys, and exact schema `flat.dogfood.dispatch.v1`.
Required `source_revision` must equal the dispatched commit. The other exact keys
are `seed_manifest`, `review_receipt`, `review_sha256`, `bootstrap_output`,
`changed_input`, `removed_input`, `production_evidence`,
`production_evidence_sha256`, `scaling_plan`, and `scaling_plan_sha256`.
The original inputs are thus preserved as manifest values rather than direct
workflow inputs. Canonical absolute existing nonlinked files are required for
seed/review/evidence/plan; bootstrap output must be new with a canonical existing
parent. Changed/removed values must be canonical repository-relative existing
nonlinked `.flat` files under `packages/Flat-Core/src/`. Digest fields are lowercase
64-hex and review/evidence/plan bytes must match before **any** configuration is
exported through fixed `GITHUB_ENV` names. Control characters and duplicate JSON
keys are rejected. The exact admitted manifest and admission/failure log are
retained. The manifest pin authenticates the reviewed configuration bundle; it
does not replace seed, evidence or scaling review, and does not assert that a
chosen Core removal is semantically valid.

The manifest values designate reviewed `seed_manifest`, `review_receipt`, independent
`review_sha256`, **new nonexistent** `bootstrap_output`, reviewed `changed_input`
and `removed_input`, existing `production_evidence` and independent
`production_evidence_sha256`, plus existing `scaling_plan` and independent
`scaling_plan_sha256`. Provision all paths locally, offline, outside checkout;
bootstrap, run-output and supplemental trees must be dedicated and disjoint.
Approval must bind the exact dispatched commit and all supplied hashes/paths.
The workflow does not invent reviews, derive trusted review hashes from files,
download latest tools, or silently reuse local dist. The Python orchestrator
binary/version and workflow/harness/guard hashes are recorded separately from
reviewed seed executable identities; observed Python identity is not seed trust.

Run receipts, command logs, partial bootstrap workspaces, reviewed inputs,
supplemental references and final prerequisite outcomes have always-run retention
steps (14 days). Unsafe/unadmitted paths are not uploaded. Runner loss, hard
cancellation or unavailable artifact service can still prevent upload; missing
artifacts remain **UNKNOWN**, not accepted. Retention capacity/quotas and protected
environment/branch policy require coordinator/operator review before dispatch.
No build, test, syntax, formatting, lint, diff check or runtime verification was
performed in the initial implementation wave.

Numeric-unboxing contract tests do not establish production Core `Double.equals(Object)` execution. That gate remains pending fresh production-input compilation and generated-code execution after the Core migration; full dogfooding acceptance remains separate.

| Feature                                       | Current coverage                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Owning tests                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Bare owner parameters | For an instance call on `Table<Bool,Int>`, a `Table` parameter accepts the same application, below an exact applied overload but above `Object?`. Boxed or nullable arguments do not acquire this match, nor do different applications. This is not a general raw conversion. `test_safe_applied_field.py` executes both source orders and checks invalid calls. |
| Explicit static imports | `import static lib/Tools` makes public static methods and public or visible static fields available in that source after lexical lookup. Repeating the same owner is harmless. Distinct exporting owners are ambiguous at the use; a package alone is not an owner. | `PrimitiveClassParser_Test`, `PrimitiveClassPartitionBinder_Test`, `Flat-Compiler/test/test_static_import.py` (generated Node execution, private overload exclusion, reversed sources and imports, missing owners). |
| Abstract methods with implicit Unit | A bodyless `public abstract visit(Node node)` ends at the closing parenthesis unless followed by `-> Type`. A later-line `abstract public` contract also terminates the preceding arrow body. A concrete direct subclass must implement the matching virtual slot. | `PrimitiveClassParser_Test`, `PrimitiveInheritanceBinder_Test` and `Flat-Compiler/test/test_abstract_visitor.py` (real `VisitorBase.flat`, minimal imported `Node`, base-typed dispatch prints `17`; invalid owner, missing override and incompatible result rejected). |
| Abstract data bases | With no explicit constructor, a data declaration takes its own uninitialized visible instance fields in source order. A subclass forwards typed arguments with `super` and overrides an abstract method. | `PrimitiveClassParser_Test` and `Flat-Compiler/test/test_abstract_data.py` (Node: `17 oak leaf`; reversed arguments rejected). |
| Explicit await on async calls | In an async method, `await partition.lookup(name).get()` uses the selected async method’s result type and suspends once, just like the implicit call. `test_explicit_await.py` checks receiver order, rejection identity and rejection of sync callers, sync overloads, noncalls and conflicting `$`. `test_explicit_await.py` also checks `store(async { return await Item().read() })` in ordinary and cascade calls in both file orders. The callback signature, not the enclosing method, permits suspension; a synchronous callback cannot borrow an async caller’s permission. This is not generalized promise unwrapping. |
| Explicit async callback blocks | `async { ... }` passes a deferred callback to an async function parameter, not an eagerly started task. A callback can start with `try { … }`; `finally` runs before the caller receives a result from `try` or `catch`. `test_async_block.py` checks generic calls, captured identity, microtask order, rejection and synchronous parameter rejection without emission. This does not certify the full lexer pipeline. |
| Callback extension fallback | `text.split({ _ == 1 })` can use an imported public `Tools.split(Text this, check(Int x) -> Bool)` when no instance overload applies. An applicable instance method wins; ambiguous instance methods remain ambiguous. `test_extension_callback.py` checks both file orders in Node and rejects missing imports, private methods, and incompatible receivers or callbacks. |
| Callback boundaries inside braced members | Type partitions retain enclosing braces around arrow arguments and local assignments in braced callbacks. Parser tests cover both compiler sources, neighboring types and a missing closing brace. `test_callback_boundaries.py` executes synchronous callbacks in Node (`5 7`). |
| Throwing branch in an `if` value | A single braced `throw` arm exits without producing a value; the other arm supplies the result type. Parser and binder tests check ranges and invalid operands. The generated Node initializer fixture checks condition and branch evaluation counts and thrown-object identity. |
| Named parent constructor arguments | `super(last: mark(3), first: mark(1))` evaluates operands in source order and leaves an omitted middle parameter to its parent default. `Flat-Compiler/test/test_named_super.py` checks generated Node output and rejected calls. |
| Same-receiver constructor delegation | Named `this(...)` operands retain source order, bind by parameter name, and allow skipped trailing defaults. Generated Node regression: `Flat-Compiler/test/test_named_delegation.py`. Not evidence for named `super(...)` or complete Bound-IR dogfooding. |
| Multiline conditional casts | In a nested ternary, `(Type)make()` stays together on a continuation line. Only the selected arm runs, and a following statement starts on its own line. |
| Prefix field updates | `++month` and `--clock.month` update mutable numeric instance fields and yield the stored value. Safe access and readonly storage are excluded. | `Flat-Compiler/test-fixtures/prefix-field` checks statement and expression updates beside postfix reads in generated Node code. |
| Qualified field postfix updates | `gate.entryCount++` and `gate.select().entryCount--` update mutable numeric instance fields and yield the prior value. Safe access and readonly storage are excluded. | `Flat-Compiler/test/test_member_postfix.py` checks receiver evaluation once, old and stored values, and rejection before emission. |
| Inline conditional assignments | A top-level `;` ends the unbraced body, so `if (flag) slot.ready = true; return` always returns. An unbraced `if` assignment can continue onto a line beginning with `?` or the matching `:`. The following `else` belongs to the `if`. | `Flat-Compiler/test/test_inline_conditional.py` executes both arms and the `else` in Node (`11 22 33`). |
| Direct assignment returns | `return lastMatch = match` stores once into a mutable local or instance field and returns the stored value. A local shadows a field of the same name. | `Flat-Compiler/test/test_return_assignment.py` checks effect order, shadowing and invalid stores. |
| Multiline inline control bodies | An unbraced return continues inside grouped arguments or after a trailing `\|\|` or `&&`. The following statement stays outside the branch. | `test_inline_logical_return.py` checks short-circuiting and a missing operand. `PrimitiveControlStatementParser_Test` checks ranges and a mismatched closer; `Flat-Compiler/test/test_inline_return.py` executes both paths in Node (`42 7`). |
| Reified class parameters | `Pattern<reified T extends Node>` retains the selected class token per receiver. `Flat-Compiler/test/test_reified_parameter.py` checks `T.class` across overloads, inherited specializations and generic factories. Raw parents, erased arguments and static forwarding without a receiver are rejected. The Java bootstrap also returns distinct tokens but accepted an unrelated explicit argument; Flat checks the declared bound. |
| Named method bounds | `inflateNode<T extends Node>(T node)` retains the bound for argument inference. | `Flat-Compiler/test/test_method_bound.py` checks returned object identity and rejects missing bounds and unrelated arguments. |
| Dotted generic calls after a newline | The parser separates `a()` from `x.on<T>()` and retains chained receivers. Generated Node execution checks `start()` then `Main.on<Int>(options.total())` in order. This exercises static dispatch, not generic instance binding. |
| Bare methods with defaults after calls | A method without a modifier can follow an expression body ending in a call. `test_adjacent_default.py` checks an omitted static field default, an explicit override, and missing or mistyped defaults without emission. |
| Contextual `range` calls | `range()` and `range(ordinal, ordinal + 1)` are ordinary calls, including when nested in another argument. One positional operand still selects the canonical `range` form. `test_range_call.py` executes default arguments and an instance overload and checks malformed and unmatched calls without emission. |
| Mixed argument shorthand | After an explicit label, a bare variable such as `greedy` means `greedy: greedy`, not another positional argument. In mixed constructor calls the same rule starts at each overload’s first named-only parameter, even before an explicit label. `Flat-Compiler/test/test_named_delegation.py` exercises reordered references and overload selection in Node. |
| Named-only constructor parameters | `Int: count` ends the positional prefix. Direct calls and `this(...)` delegation require labels for supplied arguments from that slot onward. `Flat-Compiler/test/test_named_delegation.py` checks defaults, source order and positional rejection in generated Node programs. |
| Calls in constructor defaults | A qualified static call can use earlier parameters and runs once when omitted, including through `this` and named `super` chains. Nested calls retain their closing delimiters and following parameters. Generated Node execution omits both `Seed(41)` and `1` defaults and reads their combined value (`42`). |
| Applied constructor parameter types | Constructor parameters retain nested type arguments in declaration order. Generated code passes the ordered application; swapping its arguments is rejected without an artifact. |
| Ignored data fields | `public data_ignore var Int context` remains writable but does not add an implicit data constructor parameter. The Java bootstrap executable reads private, implicit and public `data_ignore` fields from another class (`11 22 33 5`, including the ordinary constructor input). The modifier promotes all three to public; ordinary private fields remain hidden. | `Flat-Compiler/test/test_data_ignore.py` executes field writes and reads and rejects duplicate markers, computed properties and extra constructor arguments. |
| Nested data classes | `data class JsonLocation` inside a class keeps its owner's path and synthesizes constructor inputs from uninitialized visible instance fields. | `Flat-Compiler/test/test_nested_data.py` constructs by name, reads the result under Node, and rejects invalid names and arguments. |
| Dotted nested imports | `import lib/Outer.Child` exposes `Child` from that exact namespace and owner, not a top-level `Child` in `lib/Outer`. Unmodified nested classes are importable; explicitly private children are rejected at the import. Generated Node probes reverse source order and check two children, conflicting imports, duplicate children and a missing owner. |
| Nested class names in lexical scope | A braced method returning `Observer.Failure` keeps the entire qualified type in its signature. Nested generic class headers retain ordered parameters and their enclosing declaration path. Node resolves identically named children under different owners (`11,22`). |
| Trait method overlays | Matching namespace, base path and trait name publish one contract. Added methods retain their source ranges. Duplicate signatures and incompatible headers fail. |
| Same-owner nested class overlays | The nested `CompletableFuture` declarations in `Future.flat` and `Future.js.flat` retain the canonical owner, generic parent and constructor while `complete` and `error` take JS source ranges. A paired `.js.flat` may introduce a nested declaration such as `File/FileGlobal` with its own source identity under the base owner. Node checks same-named helpers under distinct owners (`11 22`); duplicate children, mismatched headers and unmatched ES6 refinements fail. A reduced generic package executes the replacement in Node (`42`); this does not cover the full Future runtime. |
| Constructor callback defaults | `cancelled() -> Bool = { false }` follows a promoted field. The [public flatc probe](packages/Flat-Compiler/test/test_constructor_callback.py) executes omitted and supplied callbacks under Node and rejects an Int result without emitting an artifact. |
| Unnamed callback inputs in interface declarations | A callback keeps its declared positional input type without requiring an input name. Node verifies a trait default and a concrete override on concrete receivers; a trailing comma is rejected. |
| Generic indexer keys | `Table<K, V>` binds `this[K key] -> V` against the declaring class and substitutes both slots on reads and writes. `Flat-Compiler/test/test_generic_index_key.py` executes both source orders and rejects mismatched keys, values and null keys. |
| Braced indexer following stored fields | A `this[key] -> Value` header remains separate from the preceding field. Generated Node code sets through the indexer once and reads the same object back. |
| Semicolonless stored fields | The parser separates later-line `lazy` getters from storage and each other, including array and generic result types. In a `testable` class, a later-line `test` declaration ends a field or expression-bodied helper. A later-line typed field terminates the previous initializer. A later-line bare method such as `check(Int value) { … }` can follow a field with or without an initializer. Generated Node reads and updates the fields through these methods. |
| Indexed receiver writes | An inline `if (ready) items[i] =` can take its value from the next line. A missing value is diagnosed at `=`. `root["--target"].value = rhs()` starts a statement after a call. `Flat-Compiler/test/test_indexed_member_write.py` checks that the getter runs once before the RHS and the original entry changes. |
| Indexed receiver calls | `incoming[index()].addAll(42)` and `provider.gates[i].release.complete(true)` start call statements, including after `i--`. `Flat-Compiler/test/test_indexed_call.py` checks single index evaluation, successive calls in order, and rejection of a bare indexed field read after decrement. |
| Array statement boundaries | A call can be followed by `identity.chars[0] = 'z'`, and an initializer by `String[] numericNames = ["Byte", "Int"]`, without semicolons. The Node fixture checks the element before and after the write and reads the second name. |
| Qualified generic locals | `Future.CompletableFuture<Bool> gate = Future.create<Bool>(ready)` selects the nested declaration of the visible owner. The Node fixture reads `true`; another owner's same-named child is not interchangeable. |
| Local named `native` | `let native = (Item)value` binds an ordinary local; `native.target` reads its member. `native[es6]` still introduces a target call. | `Flat-Compiler/test/test_native_local_name.py` executes member reads and rejects malformed calls, incomplete declarations and unknown members. |
| Native typed locals | `native Bool valid` retains scalar storage without `var`. The type and name must be on the modifier line. External JS can write `#{valid}` and Flat reads the same local; `native[target]` calls remain expressions. |
| Bare typed locals | Consecutive `Int batches` and `Bool complete` declarations need no initializers. The Node fixture writes both from external JS and reads back `2 true`. |
| Adjacent typed locals | The next typed local starts a new declaration rather than extending the preceding initializer. Node execution verifies source order and a single evaluation of the second initializer (`-1,4,1`). |
| Consecutive initialized mutable fields | A following `var` starts a new field. Generated code reads and updates distinct fields on separate instances (`1,2,1`). |
| Static initialization blocks | `static { … }` and `async static { … }` bind separate local scopes without `this`. After metadata publication each owner marks entry before traversing block dependencies, including static field reads through selected helpers. Back edges skip entered owners. Blocks run in declaration order and async effects settle before dependents and main. Rejection stops later effects and fails the Node process. `test_async_static.py` checks mixed cycles, failures and reversed inventories. Field initializers still precede blocks; mixed field/block interleaving is not covered. |
| Instance lazy getters | Each receiver caches its own result after the first successful read, including `false`, zero and `null`. A thrown initializer propagates and the next read retries. |
| Visible lazy block getters | `visible static lazy Int size { get { ... } }` runs the getter on first access and caches even zero. A setter is not allowed. `Flat-Compiler/test/test_static_lazy_array.py` checks execution and diagnostics. |
| Typed static lazy arrays | `static lazy String[]` does not require `visible`. First access initializes the array once; subsequent reads preserve its identity and contents. |
| Structured return values | `test_structured_returns.py` replays `firstReturnType` in branch, case and loop order, skipping bare returns. Its `retypeReturns` probe checks that a bare return keeps its range and required type and a present value reaches the adapter once, in both file orders. The external return probe checks segment order, non-return identity, ranges, target and name forwarding. `validateReturns` probes check that rejection receives the original operand and embedded returns forward validation context in segment order. `PrimitiveClassBinder_Test` distinguishes nested unit returns from missing required values. |
| Inherited nullable conditional arms | `PrimitiveClassBinder_Test` and `Flat-Compiler/test/test_take_conditional.py` check `type.conditional-context` on either arm. In both file orders, the generic getter fixture checks the exact message and range, settled cleanup and no output. Nullable results preserve zero, false and null under Node. |
| Adjacent nullable trait getters | `test_nullable_trait_getter.py` executes inherited and explicit `E?` observations through `Cursor<Int>` in both input orders, distinguishing null from zero. Required reads, unrelated element overrides and nullable overrides of required steps are rejected. |
| Applied trait method dispatch | `test_covariant_getter.py` executes `Read<Int>.get()` on a nongeneric `Box` in both source orders. A matching implementation must preserve explicit public visibility and return a compatible result. A private overload with different parameters does not implement the slot. |
| Positional extension array literals | `test_guard_write.py` checks fresh canonical array storage after the receiver, native precedence, overload ranking and ambiguity, deferred arguments, defaults, `$`, and once-only effects in both file orders. `test_selected_edge.py` isolates nullable selection, diagnostics and fixture lookups. Named arguments and conversion of existing native arrays are outside this fallback. |
| Array literal interface dispatch | `test_default_getter.py` executes `keys.probe()` on a `List<String>` in both file orders. Call arguments, constructor arguments and declared returns use the registered `Array<String>` constructor before the interface upcast. Overloaded named calls with omitted defaults bind literal elements to the candidate’s storage type before the nullable lift and retain source evaluation order (`String.indexOf` with `invert:`). `Char[]` constructs an empty array; bare `[]` is invalid. The implementing `Array` checks reified tokens and substituted bounds at the literal before upcast. Ordinary calls through an applied sink, including overloaded calls in structured returns, forward the enclosing instance’s token, not the sink’s. Chained `Array<String>():addAll` uses the unique applied parameter to construct a text collection and rejects incompatible elements at their source range. A declared return through `Buffer<E> → Pair<E,E> → Sequence<E>` constructs the selected buffer and dispatches `size()` in either source order. Raw storage cannot supply a method slot. The focused fixture also executes inherited and parameterized methods. Empty markers need no wrapper. The generic callback fixture executes `map<Out>` implemented as `map<R>` and rejects mismatched callback inputs and results. `test_nested_callback_result` executes inferred `flatMap` block results in both source orders and rejects unrelated result declarations and conflicting explicit type arguments. A real Core probe executes `keys.iterator.hasNext`; this does not establish FuCli overload resolution. |
| Empty array defaults | With a declared `Array<E>`, `String[] names = String[]` constructs that array with the declared String element. `native_array Int[] raw = Int[]` retains native storage. Both reject mismatched element types. |
| Throw at the start of an implicit callback | The callback transfers the original exception object. A missing throw operand reports its source range and emits no artifact. |
| Integral bitwise AND (`&`) | Reduced precedence/type checking and generated signed/unsigned 32-bit execution. `Long`/`ULong` masks retain their semantic width and fail ES6 emission until the target has an exact 64-bit representation. |
| Inherited applied receiver | A nested `CompletableFuture<V> extends Future<Bool,V>` calls the inherited declaration with checked `Bool,Int` inputs on `CompletableFuture<Int>`. The generated program returns the second argument; swapping inputs is rejected. |
| Bare constructors in generic factory callbacks | In `items.ensure(key, { Array() })`, the substituted callback result supplies `Array<Object?>` before a separate or chained `add(data)`. The expected type cannot override the caller’s import or replace explicit `Array<Int>()`. | `PrimitivePartitionCallbackBinder_Test`: `a bare callback constructor receives the applied result before chaining`. `test_generic_lambda.py`: `test_factory_result_uses_applied_owner`, `test_factory_result_respects_imported_owner` and `test_factory_callable_precedes_hidden_constructor` run generated ES6 or check the rejection range and absent output in both source orders. |
| Named generic constructor arguments | `PendingChannelSend<Type>(value: value, future: completion)` parses with labels intact. Generated Node coverage with an explicit constructor and reversed labels checks source-order evaluation and declaration-order storage. This does not establish implicit data-class constructor synthesis or package execution. |
| Contextual `named` | `named.add(amount: 2)` uses a local receiver; `named(value: named)` is an ordinary call. A separate target selects the explicit `named sum(...)` form. | `PrimitiveExpressionParser_Test` checks ranges and malformed labels. `Flat-Compiler/test/test_contextual_named.py` executes the receiver call in Node (`42`) and rejects a Boolean argument. |
| Bare positional generic instance call | `on<T>(value, callback)` after an initialized local resolves on the implicit receiver; explicit method arguments determine the callback parameter types. Generated Node coverage checks two invocations and a callback result. This does not establish execution of the EventStream package. |
| Named assignment in an if condition | `else if (writer = find(candidate))` runs the lookup once when reached and stores even a null result. The condition tests the stored Boolean or reference presence. `Flat-Compiler/test/test_if_store.py` exercises a mutable instance field and local in Node and rejects immutable targets, incompatible values and missing operands. |
| Named assignment in a while condition | A checked local store executes at the condition site on each iteration. Generated Node coverage awaits four calls, observes `0`, `false`, and `""` in the body, and observes the terminating null in the assigned local after the loop. A checked `while (cur != null)` proves the local present only on body entry; calls and member reads discard mutable proofs, not immutable snapshots (`test_safe_applied_field.py`). |
| Structured break | `break` exits the nearest loop or match after cleanup. A completed loop cannot own a later jump in `finally`. | `Flat-Compiler/test/test_loop_break.py` checks execution and exact invalid jump ranges in both source orders. |
| Constructor field inputs | `construct(this T x)` initializes existing instance storage; `public var T x` promotes a mutable field. A generated Node fixture combines both with an arrow-body field write and reads both results. The older `this input` self-typed parameter remains distinct. |
| External comment interpolation | `#{[Comment "@vite-ignore"]}#{module.chars.data}` emits a JS block comment immediately before the resolved operand. Quote escapes are preserved and embedded `*/` is escaped. |
| External statement interpolation | A local named `external` leaves later Flat blocks intact, including the next method after `external.code`. Whole and incremental lexing keep braces and apostrophes in `//` and `/* … */` comments inside the external CODE token. A generated constructor executes nested JS and the following external statement. In `File.js.flat`, `entries.add(File("#{location}/#{String(filename)}"))` parses as one external hole. Nested string operands retain the CODE token and their own columns, including on malformed input. The `createReadStream` form `#{stream.emit("data", String(data))$}` suppresses implicit await on the selected outer call only. A reduced Node callback receives the promise and observes its result. Invalid paths and duplicate suffixes report the offending `$`. `Future.js.flat:14,37` retain the CODE token and inner operand positions. In statement position, `#{completed = true}` writes a mutable instance field and `#{throw CancellationException()}` throws a checked value. Node probes read `#{items[pos].score}` from a raw array and `#{args[0].count}` from production `Array<String>` built with the selected String and Array constructors. Reduced probes exercise a callback and a guarded throw; malformed operands, shadowed or immutable targets and incompatible values are rejected. Two-part opaque paths through an instance field retain both field identities and ordinary visibility. Both source orders execute a visible generic signal flag update and resolver call once; private flags and resolvers are rejected. This does not establish full Future runtime support. |
| External callback projections | `#{options.map((option) => option.chars.data).data}` keeps `=>` distinct from assignment. In `#{item.map({ _.code + 2 }).code}`, the inner brace closes the implicit lambda, not the external hole. Quoted braces are ignored when finding the boundary. A generated Node test prints `9`; an unknown callback member prevents artifact publication. |
| Local `external_name` | Typed `external_name var` locals reserve their spelling independently of `native` and `native_array`. Raw writes and Flat reads share lexical storage. Invalid strict ES6 binding names fail before emission. |
| Parameter `external_name` | The declaration reserves its parameter spelling even without raw uses. Raw blocks still see ordinary visible parameters. The ES6 name plan keys both contracts by storage identity and rejects same-scope spelling collisions. Node coverage checks `typeof obj`, `Object.entries(obj)` and identity-preserving returns. |
| Mutable property alias | `visible var T name <=> backing` forwards reads and writes to a distinct named target, including array storage. The Java bootstrap and `Flat-Compiler/test/test_property_alias.py` both print `3 7 9` for initial, internal and external access; removing `var` rejects writes. |
| Mutable block property | `var`, `visible var` and `public var` instance blocks accept `set { ... }` (implicit `T value`) or `set(T next) { ... }`, as do `var static` and `public var static`. Both setter forms allow assignment from the declaring class and an unrelated class. Naming the input does not change accessor visibility. A non-lazy instance `visible T? name { get { ... } set(T next) { ... } }` accepts an independently typed, named input; the read remains nullable. This last form is a Flat extension used by Airship’s Package source accessors: Java treats non-`var` writes as final. `Flat-Compiler/test/test_typed_property.py` exercises both source orders. Plain assignment statements (including `Type.name = value` for static properties) call the setter; plain writes to visible getter-only blocks report `binding.read-only-property` on the instance or type-qualified member access. Compound and value-producing writes are not covered. Public writable owner-parameter blocks with explicit null returns preserve absence on specialized concrete and matching bodyless trait reads, not writes (`test_safe_applied_field.py`). |
| Stored let fields | `let Object jsDate` declares instance storage, not a getter. The declaring constructor can initialize it; ordinary Flat method writes are rejected. `Flat-Compiler/test-fixtures/readonly-storage` exercises independent dates in Node. |
| Read-only let getters | `let Int[] items => current` computes a value on each read, without storage or a setter. Neither `items = ...` nor `this.items = ...` can replace the property; a shadowing mutable local remains writable. |
| Bare typed arrow getters | A later-line `Type name => expression` starts a getter after initialized storage or a property body, including applied types such as `HashMap<Class<Node>, Writer>`. The getter does not declare storage. | `Flat-Compiler/test/test_bare_getter.py` executes forward and nested generic reads and rejects same-line headers, missing bodies and incompatible returns. |
| Array-valued arrow getters | `Int[] items => [11]` declares a getter, not storage. A base method reading `this.items[0]` sees `11` on the base and `42` on the overriding child under Node. |
| Visible block getter with generic return | `visible Pair<K,V> stepNext { get { ... } }` is a zero-argument member, not an initialized field. A generated `Cursor<K,V>` property-read test returns the receiver twice and increments its field exactly twice. |
| Nested generic class declaration | Source-context binding retains the enclosing type path. Generated Node test constructs `Map/Iter<V,K>` from `Map<K,V>` and reads both fields. Duplicate sibling and unnamed nested declarations are rejected. This does not establish execution of the full `HashMap` iterator. |
| Expression-bodied indexed assignment | Reduced `receiver[key] = value` result: generated Node test verifies receiver/index/RHS order, one setter, no getter, and the converted storage value as the result. Not indexed compound assignment or package acceptance. |
| Match after an indexed initializer | A following `match` starts a statement. The generated program selects either listed label or continues to the next return for an unmatched value (`0,0,9`). |
| Primitive local defaults | `var Int index` starts at zero each time the declaration runs. Other numeric primitives start at zero, `Bool` at `false`, and `Char` at the zero code unit. | `Flat-Compiler/test/test_primitive_local_defaults.py` checks loop re-entry, explicit values and rejected declarations in both source orders. |
| Declaration receivers | `(let trimmed = trim(n)).first` selects a field on the initialized value. The right side of `&&` can reuse `trimmed` without repeating the initializer. | `Flat-Compiler/test/test_declaration_postfix.py` checks evaluation order, short-circuiting and invalid member and declaration diagnostics. |
| Named receiver calls | `log.debug(message)` calls a named member. `log.(message)` is invalid at the opening parenthesis. | `Flat-Compiler/test/test_json_member_call.py` executes the Json parse-start calls with a test logger and rejects missing and unknown member names. |
| Colon calls on local receivers | A colon call preserves the receiver (including a dotted call result inside another call’s arguments), evaluates the receiver and argument once, and does not consume the separator of a conditional expression. Ordinary dot calls still return the method result. |
| Escaped interpolation markers | An odd backslash count makes `\#{` literal, even without a matching brace. An even count leaves the interpolation active. `Flat-Compiler/test/test_escaped_template.py` executes mixed template text followed by a bracket literal and rejects an unclosed active hole. |
| Conditional text arguments | A static call expecting canonical `String` constructs only the selected source-text arm of `negative ? "-0" : "0"`. A native variable in either arm remains native. | `Flat-Compiler/test/test_conditional_text_argument.py` |
| Nested conditional interpolation | In `"prefix #{flag ? "inner #{value}" : ""} suffix"`, the inner quote does not end the outer string. Nested holes can themselves contain quoted operands, including `"}"`, and callback blocks. `Flat-Compiler/test/test_nested_interpolation.py` executes both branches and checks that missing names and unclosed holes publish no artifact. |
| Computed String results in external JS | Expression holes wait for inferred results and read the declared `flat/String.chars` and `StringCharArray.data` fields once. Native string and character-array backing render as JS text. Explicit String constructors keep their boxed result; storage paths remain unchanged. |
| Class literals in field initializers | `static Logger log = Logger(Main.class)` passes the declared metadata value to a nullable `Class?` parameter. The selected constructor initializes omitted defaults. Unknown owners, incompatible parameter types and positional arguments in named-only slots fail before emission (`Flat-Compiler/test/test_initializer_metadata.py`). |
| Root class metadata | `flat/Object.class` uses one lazy declaration-owned `flat/meta/Class` value with empty interfaces and fields. Safe parent lookup stops at the absent root extension. Other classes do not yet have general field reflection. `test_metadata_contract_literal` checks the canonical `Class<T>` to bare `Class` view for parents and fresh contract literals. An exact `Class<Int>[]` overload wins over `Class[]` for `[Class<Int>()]`; mixed descriptors select the bare view in either order. Applied targets and existing arrays remain invariant. |
| Member reads in structured array arguments | Array elements inside a constructor call after a guard retain caller scope and evaluate once in order. | `Flat-Compiler/test/test_structured_array_member.py` checks fields, getters and rejected accesses. |
| Static array literal upcasts | A static call can construct canonical `Base[]` storage from a fresh `[Leaf()]` when `Leaf` extends `Base`. Sibling reference producers can share a declared base in a fresh literal. Each literal is widened independently without discarding generic overloads. A literal `null` in a nullable slot supplies no generic evidence; other arguments must resolve the type parameters. The entire call must match, including later arguments. An exact `Leaf[]` overload wins. Existing arrays remain invariant. | `Flat-Compiler/test/test_applied_array.py` checks both source orders, once-only producer effects, nullable receiver arguments, overload selection, and rejection of stored arrays and unrelated elements. |
| Mixed array calls with callbacks | An ordinary instance method supplies the positional lambda's function type per overload, alongside an array literal, shorthand or explicit labels, and omitted defaults. A missing label inside a callback points to the offending argument. An ordered named prefix after a positional lambda may omit a trailing callback default; `test_future_receive.py` checks inference and once-only evaluation. | `Flat-Compiler/test/test_named_collection.py` checks implicit and explicit receivers in statements and expressions, generated Node output, and rejection without an artifact in both file orders. |
| Guarded local captures in member callbacks | Positional and named callbacks can read a guarded nullable `let` through a predicate argument. A deferred read cannot rely on a guard on a `var` or parameter. | `PrimitivePartitionCallbackBinder_Test` checks lexical identity and applied invocation. `test_guarded_predicate_capture` executes direct and snapshot reads in both source orders and checks ranges and artifact preservation for unsafe reads and invalid predicate arguments. |
| Nullable callback receivers | A direct lambda call on a nullable receiver reports `type.call-receiver` at the receiver before binding the lambda. A throwing guard on a stable local preserves the callback context. | `test_default_getter.py` executes a guarded generic `map` and rejects unguarded shorthand and explicit callbacks without emission in both source orders. `test_required_function_metadata` distinguishes missing metadata from a missing `firstWhere` match and checks both guards. |
| Nullable declared array arguments | Array literals construct declared storage before the nullable lift. A throwing guard on a stable local permits indexed reads. Unguarded reads report `type.array-receiver` at the receiver. | `test_nullable_indexed_metadata` executes two indexed field updates and checks rejected local and member receivers without emission in both file orders. `test_metadata_presence_assertion` uses a nullable local for a null comparison and rejects `null` for the nonnullable array and its count. |
| Nested empty array construction | `Token[][]` constructs an empty outer array of `Token[]`; a nonempty bracket remains indexing. The Node fixture appends two independent rows and prints `0 2 1 0`. |
| Eager static trait fields | `visible static EmptyOutputStream EMPTY = EmptyOutputStream()` has one storage location owned by `OutputStream`. Generated Node tests check construction once before main and identical references through two implementations. Missing, duplicate and incompatible initializers fail without emission. |
| Static lazy trait defaults | Implementing classes initialize and cache their own inherited getter value. A concrete override wins; invalid or unsupported declarations do not emit JavaScript. |
| Concrete `override visible` stored fields | The parser retains the field type, visibility, and declaration range. Generated Node code checks object identity and separate storage across instances; trait dispatch is not covered by this check. |
| Locals in if initializers | In `let result = if (ok) { let x = find(); use(x) } else { fallback }`, only the chosen arm evaluates its declarations, in order. Its names do not escape. | `Flat-Compiler/test/test_if_arm_locals.py` checks effect order, same-name locals, scope errors, missing results and type mismatches. |
| Return if blocks | Direct `return if` arms can introduce branch-local variables and end in a value, explicit return, or throw. A nested guard can run before the result even without a preceding local, or return early. No matching arm means execution continues. | `Flat-Compiler/test/test_return_if_blocks.py` checks selected effects, explicit fallback returns, scope isolation, and invalid exits. |
| Partial return if | A direct `return if (a) { x } else if (b) { y }` without a final `else` returns or throws on the first match and otherwise continues. Value expressions still require `else`. | `Flat-Compiler/test/test_partial_return_if.py` executes ordered effects, throws and misses, and rejects malformed or ill-typed arms. |
| Arrow return match | `return match selector { label => value ... }` evaluates the selector once, returns the first matching result or propagates its throw. Only an explicit default handles a miss; otherwise execution continues. Uses statement match labels, not general pattern expressions or block results. | PrimitiveControlStatementParser_Test checks ranges and missing results; Compiler_Test runs `return-match/Main.flat` under Node (`889914406627`). |
| Qualified member labels in match arms | Dotted labels retain their source ranges and resolve in class scope against the matched type. The rebuilt compiler executes second-label, first-label, and default dispatch in the Node fixture (`219`). |
| Implicit lambda statement bodies | A single expression still supplies the callback value. Indexed assignments and successive calls use statement syntax; the Node fixture checks stored object identity and call order. |
| Contextual ref | `ref` reads an ordinary name in `forward(ref, other)`; `ref increment` still selects a function. | `Flat-Compiler/test/test_contextual_ref.py` executes both together and checks malformed targets, unknown functions and unbound names. |
| Contextual lambda references | `increment(lambda)` reads a local named `lambda`. At an expression head, `lambda(Int n) => n` still introduces a typed callback. The Node fixture passes `41` and prints `42`. |
| Single-name arrow callbacks | `item => item + 1` takes one contextually typed input. The body may also be a braced block. In a generic member call, the next comma starts the next argument. |
| Applied types in explicit lambda parameters | Type-argument commas stay inside the parameter type. The parser checks parameter boundaries and ranges; the Node fixture passes an object through `(Pair<String, Object> pair) => pair` and checks identity. |
| Ordered class type parameters | Reduced two-parameter slice: ranged declarations, distinct owner/ordinal identities, duplicate and explicit arity rejection, positional field reads, and generated Node execution with ordered reification. Not full `HashMap` or Project-Loading execution. |
| Chained-label statement match                 | A bare return before a new-line statement match leaves it independent; grouped qualified labels share bare or valued returns without replay. Non-unit methods reject bare returns at the keyword (`type.return`). See `test_match_return.py` (both file orders). Literal labels share one switch body; selector evaluated once; source-token ranges and dangling-label rejection. Foreach continue advances nearest loop through if/switch; nested loop continue isolation covered; reduced break remains unsupported pending a dedicated vertical slice. Ordinary while-loop continue retains lexical loop context through try/catch/finally and executes cleanup under Node. Collection lowering recursively handles switch cases and try/catch/finally bodies, preserving immutable container metadata and execution order. Foreach continue through try, catch or finally advances the nearest loop once after cleanup. An unowned continue reports its source range. Not general pattern matching or complete Int support. | Parser control tests, BoundIR_Test, Es6ReceiverOverloadExecution_Test (bounded Node)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| Scalar-native storage syntax                  | Syntax-supported: explicit `native` evidence on function/constructor parameters, stored fields, and locals; separate from `native_array`, with source ranges and overlay retention. Semantic adaptation and generated execution are separate acceptance work; no native-return grammar added.                                                                                                                                                                                                                                                                                                                                                                                                                                                          | [Parameter/field parser](packages/Flat-Parser/src/flat/parser/flat/PrimitiveClassParser_Test.flat), [Local parser](packages/Flat-Parser/src/flat/parser/flat/PrimitiveStatementParser_Test.flat)                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Native storage clear                          | Reduced bound/lowered/ES6 execution slice. Dedicated native-storage clearing; no global nullable-to-element conversion. Full real Array closure remains incomplete.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | [Binding](packages/Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveClassPartitionBinder_Test.flat), [IR](packages/Flat-Bound-IR/src/flat/bound/BoundIR_Test.flat), [Node execution](packages/Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6ArrayOverloadExecution_Test.flat)                                                                                                                                                                                                                                                                                                                                      |
| Consecutive safe call statements | Newline-separated `frontMatter?.cancel()` and `topLevelTypes?.cancel()` independently skip absent receivers. A unit-returning call has no nullable result. | `Flat-Compiler/test/test_safe_statements.py` checks effect order, absent receivers, and rejection of reads and unknown methods. |
| Safe calls after fallback locals | `source?.defaultExports` followed by `.filter(...).forEach(...)` starts a separate call chain after a `?:` initializer. | `Flat-Compiler/test/test_safe_fallback_chain.py` executes consecutive safe field and method calls, checks null skipping, and rejects malformed arguments and unknown methods. |
| Multiline null fallback | A call on the line after `?:` belongs to the fallback expression. `Flat-Compiler/test/test_multiline_fallback.py` executes both paths, checking one left evaluation and a lazy right call chain, and rejects missing or incompatible operands. |
| Typed declaration in an if guard | `if (Item child = owner?.getArg(7)) return child` checks the simple type annotation and tests the stored result for presence. The successful branch sees the non-null reference. | `Flat-Compiler/test/test_typed_guard.py` checks single evaluation, identity, absence, type mismatch and scope. |
| Generic/reference declaration condition guard | Reduced typed-Bool guard slice with binding and ES6 execution. Initializer evaluated once; nullable Bool requires presence and true; primitive-condition rejection retained. Not general truthiness or complete generic/reference semantics.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | [Binding](packages/Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveClassPartitionBinder_Test.flat), [Node execution](packages/Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6ArrayOverloadExecution_Test.flat)                                                                                                                                                                                                                                                                                                                                                                                                     |
| Generic qualified/nested field type syntax    | Syntax-supported only, including malformed-input diagnostics. Semantic binding, lowering, emission, and generated execution pending.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | [Parser](packages/Flat-Parser/src/flat/parser/flat/PrimitiveClassParser_Test.flat)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| Numeric constructor literals | Ordinary overloads win first. Positional constructors can then use a fitting signed decimal literal for `Byte` or `Short`, or contextualize a decimal floating literal as `Float`. No general variable narrowing. | `test_numeric_literal_constructors` checks bounds, ranking and generated execution in both source orders. |
| Numeric-family unboxing to Double             | Typed IR/binding/ES6/Node subset: resolved Number/virtual `realValue`, source and projection once, preserving NaN/infinities/signed zero. Null/non-number throws TypeError; no String/Bool coercion. Integral targets and missing projection evidence receive source-ranged unsupported diagnostics; general narrowing remains pending. Legacy coercion IR is not accepted production semantics.                                                                                                                                                                                                                                                                                                                                                       | [IR](packages/Flat-Bound-IR/src/flat/bound/BoundIR_Test.flat), [Conversions](packages/Flat-Type-System/src/flat/semantic/types/TypeConversion_Test.flat), [Partition binding](packages/Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveClassPartitionBinder_Test.flat), [Fallback binding](packages/Flat-Name-Binding/src/flat/semantic/binding/primitive/PrimitiveExpressionBinder_Test.flat), [Emission](packages/Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6ExpressionEmitter_Test.flat), [Node execution](packages/Flat-ES6-Bound-Writer/src/flat/writer/es6/bound/Es6ReceiverOverloadExecution_Test.flat) |
| Postfix dollar suffix (`$`)                   | On instance and positional qualified static producers of canonical `flat/future/Future<T>`, `$` skips implicit `get()`. Bare generic instance calls also select `get()` after overload resolution, as checked by `test_applied_signal_wait`. On qualified static calls it also suppresses async await, including inside expression callbacks; synchronous factories still evaluate arguments once in order. See `test_future_receive.py` and `test_default_getter.py`. This does not establish general promise or safe-call semantics.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | [Lexer](packages/Flat-Lexer/src/flat/lexer/Lexer_Test.flat), [Expression parser](packages/Flat-Parser/src/flat/parser/flat/PrimitiveExpressionParser_Test.flat), [Class parser](packages/Flat-Parser/src/flat/parser/flat/PrimitiveClassParser_Test.flat)                                                                                                                                                                                                                                                                                                                                                                             |
