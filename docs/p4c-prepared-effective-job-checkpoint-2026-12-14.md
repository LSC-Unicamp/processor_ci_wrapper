# P4-C prepared effective-job checkpoint, 2026-12-14

Foundation `e58a690`. The frozen comparator is
[`legacy-wrapper-effective-input-baseline.json`](legacy-wrapper-effective-input-baseline.json),
SHA-256 `b0695f1272aa00d13c94a682bea410d2b6e2cda9dcb62a9af1229e7b3df04567`.
All its commands were **intercepted**, with `commands_executed=false`; it is an
API projection before `main.py` source preparation, mapping and final validation.
This checkpoint changes no frozen gate or CFG-02 decision.

## One newly executed prepared VHDL job

I ran one F03x `main.build_wrapper` job from a disposable archive of source
revision `c8d82f8b97530aabd5bd11cbb5dc4f0a9dee8a81`, with the unchanged
authored config SHA-256 `35a38a22094b2b1afae40c0203d4d2bb8cdce721ffe8f63e416e5163f8ec436f`,
patch SHA-256 `4298791209a68b4aa4b2287d4b37c827a44eb690cfcdd4b2d833736c643f52cf`,
and pinned overlay SHA-256 `a7c6dec66126748d8a3a04d40edb3768ff78ac998d38037cd25f9f298a71a575`.
The job used `main.py` SHA-256 `95eb150edbc44a1860ad709f52e5913696f017acd9f321262c60d2481578d654`,
GHDL 6.0.0 and `/usr/bin/ghdl` SHA-256 in the
[new normalized executed-job fixture](../tests/fixtures/p4c_f03x_prepared_job_20261214.json)
(fixture SHA-256 `e7256f9233cf01ec4c9a4376c0681ebff855860e0aff4d853218e172625df6b2`).
Its import, elaboration and runtime returned `[0, 0, 0]`; the validator found
the signature and reported `smoke_only=true`. All three actual GHDL commands
ran with cwd `{BUILD_DIR}` and `--work=work`.

After replacing the original source root with the private prepared source
root, the original overlay path with the private staged candidate path, and
the old Wrapper root with the current root, **each executed argv list equals
the corresponding frozen captured list with exactly two tokens removed**:
`--latches` and `-DPIPELINED_WISHBONE`. The first is an authored Verilator
flag omitted for GHDL by the selected compatibility path. The second is an
authored Verilator macro translated into the selected VHDL boolean generic
`PIPELINED_WISHBONE=true`; the generated harness forwards it. The source
list remains nine entries in the same order and library `work`; the selected
overlay and promoted wrapper have the same SHA. The current preparation
copies sources into `/var/tmp` and validates a staged wrapper candidate,
which explains the remaining absolute-path changes. The test compares every
argv token rather than inferring equality from a signature or a source count.

The archived source and patch independently reconstruct the selected
prepared-source digest map in the fixture. The patch changes only
`RTL-Processing_Pipeline_TMR.vhd` (`d9151962…` to `8574c714…`) and
`RTL-Program_Counter_unit_TMR.vhd` (`60c6012e…` to `df785128…`) among the
nine selected sources. This establishes the expected preparation bytes from
the pinned patch; the GHDL receipt did not hash each file at the moment of
read. The memory image has the same SHA in old and current Wrapper
(`5adad510…`), while `internal/memory.vhd` changed from old Wrapper SHA
`a476936d…` to current `6860b343…`. That file-content drift and the generated
harness's old effective bytes are outside the captured API argv and are not
classified as equal inputs here.

## SV evidence and current blocker

The earlier [executed Ibex `main.py` receipt](cfg02-wrapper-ibex-main-actual-job.json),
SHA-256 `0ca9bbd2779c4f5856c30bb1e8c1292ff49be1ebabb33e9e3a0e2978569226b4`,
used the frozen config SHA and source revision, copied the pinned overlay
`795a51ea…`, and ran Verilator compile and runtime with zero return codes.
It selected all 58 authored `files` for preprocessing, then discovered seven
more sources for the final 65-source compile. The original 58 first differ
in order at index 30. Its final argv also adds the source-root include,
uses the staged output include in place of the overlay directory, and adds
`-DENABLE_SECOND_MEMORY` plus `-DRVBENCH_DATA_MEM_WIDTH=32`; both sides carry
`-DPIPELINED_WISHBONE`. These are real final-job differences from the
58-source frozen API projection. The receipt's signature pass is smoke only.

A fresh Ibex replay on 2026-12-14 stopped **before HDL** at the probe's
pinned-overlay preflight: the live RV-Bench overlay SHA is
`7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627`,
not the receipt's required `795a51ea…`. Its config and source revision still
match the frozen capture. No current Ibex Verilator command or outcome was
created, and this checkpoint does not substitute the changed overlay for
the reviewed artifact. The saved executed receipt remains evidence only at
its own pinned historical boundary.

## P4-C disposition

1. **Final effective jobs: Open.** The new F03x prepared final job has an
   exact, classified argv comparison to the captured API shape. The saved
   Ibex SV final job has a classified source/flag comparison, but its fresh
   replay is blocked by overlay drift. Neither has an executed frozen
   `main.py` counterpart; captured API argv cannot establish historical
   final-job equality. T02x's saved prepared job and NEORV32's selected
   model-free job remain at their existing evidence levels. Current T02x
   config SHA `e553717e…` differs from frozen `b173d552…`, so no T02x
   replay was attempted.
2. **VHDL response parity: Open.** This F03x result proves compile and
   signature smoke, not positive/negative memory response traces. The
   [selected NEORV32 response pair](p4c-neorv32-selected-response-pair-2026-12-12.md)
   remains one separate, bounded response fixture; its current validator
   still reports signature or timeout. The [new old-input reconstruction](p4c-neorv32-old-job-reconstruction-2026-12-12.md)
   stops at the missing `neorv32` library and is not the captured job's run.
3. **Unchanged inputs: Open across the P4-C set.** F03x config, source
   revision, patch, selected overlay and reconstructed preparation bytes are
   pinned, and the source/config checkout was unchanged after the job. The
   receipt does not prove an atomic hash-to-tool-read identity for every
   final input; Ibex's current overlay has drifted.

Source-only replay of the comparison and patch reconstruction:

```sh
python -m pytest -q tests/test_p4c_prepared_job_checkpoint.py
```

The same file contains one opt-in, one-job GHDL replay (`RUN_P4C_F03X_PREPARED=1`)
with resource and source preflight. Run it only when the shared Wrapper HDL
slot is free. CFG-02 equality/publication remains a separate cross-tool
decision.
