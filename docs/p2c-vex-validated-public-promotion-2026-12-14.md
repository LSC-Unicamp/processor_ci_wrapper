# Opt-in validated public Vex Dual promotion

Foundation: accepted Wrapper `62a8de0`. Risk: high, staged cross-tool validation and promotion. This adds `--vexriscv-dual-validate` / `vexriscv_dual_validate=True` only for the exact pinned public VexRiscv Dual SIMULATION route. Omitted and false retain the previous candidate bytes and promotion behavior. The validator uses a production-owned fixed bench with SHA-256 `57db5489aeca16e2262491fe14e8fe332ef5c9caa14f5168a5426797247cecb0`, copied byte-for-byte from the accepted public store/load fixture. It does not import tests or invoke SBT, a model, or the generic signature validator.

The staged candidate must be the accepted SHA-256 `af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`. The existing exact config, selected Vex RTL, checkout, tool, source association, renderer and endpoint admission runs before staging and again after validation. The validator checks the bench, endpoint, Vex source, Verilator and candidate hashes before and after its run. It compiles the **staged path** with `/usr/bin/verilator --binary --timing -j 1 -Wno-fatal --top-module tb`, then requires a zero-exit run, no fatal, exactly one bounded response-aware pass marker, at least eight instruction sink requests/responses, two data sink requests/responses and CPU data responses, one load writeback, following execution, and stored word `42`. Any compile/run/timeout/count/final-state failure raises before `os.replace`. The promotion path rechecks source-derived text and candidate digest, and its temporary sibling staging directory is removed on failure.

Before launch, `MemAvailable` was 14,672,532 KiB and `/tmp` had 6,181,404,672 free bytes, above the 12 GiB and 4 GiB thresholds. The focused command was:

```text
python -m pytest -q tests/test_p2c_vex_public_promotion.py::test_two_validated_public_vex_jobs_reproduce_candidate_and_verdict --basetemp=/tmp/wrapper-p2c-vex-validated-run
```

It passed 1/1 in 13.09 seconds. Two serial separate build roots produced the identical candidate digest above and the identical verdict `VEX_PUBLIC_DATA_PASS i_req=8 i_ack=8 d_req=2 d_ack=2 cpu_d=2 wb=1 exec=1 stored=0000002a`. Compile wall times were 6.39 and 6.33 seconds, peak process RSS 401,752 and 399,308 KiB. Run wall time rounded to 0.00 seconds, peak RSS 4,272 and 4,312 KiB. Each scratch root used 1,557,810 bytes. Exact argv, compiler/run output, time records and result JSON are saved under `/tmp/wrapper-p2c-vex-validated-run/test_two_validated_public_vex_0/`.

The focused pure failure-preservation check passed 1/1: a rejected staged verdict left known-good bytes intact and removed staging. The existing four pure promotion controls passed before the positive run. Python syntax and `git diff --check` passed. The active public Vex runtime test's directly stale `main.py` pin was refreshed after review without rerunning its unchanged HDL bench.

This is one fixed error-free, independent-sink store/load program and one exact staged candidate. It does not establish other programs, address/burst/error/reset behavior, physical RAM organization, a general Vex validator, or closure of the broader Phase 2 or P2-C scope.
