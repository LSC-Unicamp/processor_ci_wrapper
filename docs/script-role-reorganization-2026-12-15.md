# Wrapper script role reorganization

The public `main.py` generation command and `run-all.sh` batch command keep
their paths. Production modules remain under `core/`. The 69 runnable evidence
commands remain flat in `scripts/` because their source and root-resolution
conventions assume that depth. The [command catalog](../scripts/commands.md)
groups them by capture, directed qualification, mapping, response, final-job
replay and local tiers; filenames now describe the task instead of a phase or
gate ID. The 13 private helpers remain in `scripts/qualification/oracles/` and
`scripts/qualification/support/` with phase-free names. Their flat symlinks
were removed, so each helper has one source file and a package import.

The current tier entry point is:

```sh
python3 -m scripts.qualification_tiers quick --artifact-root /tmp/wrapper-quick-RUN
python3 -m scripts.qualification_tiers protocol --artifact-root /tmp/wrapper-protocol-RUN
python3 -m scripts.qualification_tiers core --artifact-root /tmp/wrapper-core-RUN
python3 -m scripts.qualification_tiers broad --artifact-root /tmp/wrapper-broad-RUN
```

The two real-core matrix commands are `python3 -m
scripts.pico_wiring_matrix` and `python3 -m scripts.neorv32_wiring_matrix`.
Each still requires its `--run-root` and `--output` arguments. Existing tests
and runner-to-runner imports refer to the new canonical paths. Historical
receipts, hashes, snapshots and their recorded old command text are unchanged;
the old command is reproduced from the checkout named in that receipt. A
current run has a new script hash and cache key and is never presented as the
old result.

This is a command-layout migration. It changes no generated wrapper,
protocol adapter, effective job policy, frozen gate ID or supported route.

Verification on this checkout: all 1,516 tests collected; syntax compilation
and `git diff --check` passed; `main.py --help` and `bash -n run-all.sh`
passed; the renamed quick and protocol tiers passed 54 tests plus seven
subtests and six live protocol fixtures; both renamed real-core matrices
passed and detected their four selected mutants. A focused set of 29 helper
tests and three subtests passed. A broad run was stopped after reaching 86%
because `/tmp` free space approached the runner's 4 GiB launch threshold;
its 632-second run is **incomplete**, not a suite pass.

That broad attempt exposed saved-evidence checks that pinned the old script
paths or bytes. The exact 48 affected node IDs now have old-script pins in
`tests/fixtures/archived_evidence_pins.json`, following the existing rule to
skip archived checks when their inputs drift. Their receipts and reference
bytes were not edited. Other tests in the affected modules still run: the
focused rerun passed 16 and skipped 49 (including one prior skip). The saved
ACT source check keeps its historical expectation and separately pins the
phase-free script identity; its focused test passes. These archive skips do
not substitute for the six current protocol checks or two current core
matrices above.

The final run of all 53 directly modified test modules passed 130 tests and
31 subtests, with 66 archived or previously skipped cases. It took 19.80
seconds. This is the focused regression result for the script migration; the
broad suite remains incomplete as recorded above.

The [Phase 6 receipt](p6-local-qualification-closure-2026-12-15.md) remains
evidence from its earlier checkout and keys. Current tier runs have new keys.
