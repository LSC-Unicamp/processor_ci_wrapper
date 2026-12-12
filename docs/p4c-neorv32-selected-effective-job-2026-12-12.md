# NEORV32 selected model-free effective-job receipt

Foundation `6cf791f`. This is a **new executed selected job**; it is separate
from the frozen historical API capture in
`legacy-wrapper-effective-input-baseline.json`, which explicitly has
`commands_executed=false`. It does not establish historical equality or ISA
behavior.

The selected RV-Bench development config SHA-256 was
`9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba`.
The pinned external source checkout was
`352535060d629fe2d268020e85b7959b83774581`; all 20 ordered CPU source
bytes matched the accepted `SOURCES` inventory. The exact selected generated
wrapper from the accepted development migration was copied without byte
changes to `tests/fixtures/p4c_neorv32_selected_wrapper.vhd`, SHA-256
`64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c`.
That fixture deliberately preserves five trailing-space lines from the
generated artifact. The historical overlay remains a separate artifact at
SHA-256 `6ed1b6fda1278c3afea808fa2c7b697e90ed8554a1426a1028209cd0fe6c102b`;
it was **not** compiled in this selected job.

The opt-in focused test executes the public `main.py --validate` route with
this existing wrapper, the 20 explicit `--rtl-file` inputs, VHDL-2008,
`--vhdl-work-library neorv32`, and `--second-memory`. It does no generation,
preparation, patching or model inference. The 47 exact typed CPU generic
actuals and 13 port associations are pinned in the already generated wrapper;
there are no CLI `--vhdl-generic` options because those options target
wrapper-level generics rather than the embedded CPU instance. A private PATH
shim delegates every stage to SHA-pinned `/usr/bin/ghdl`, recording the actual
argv, input-file SHA-256 values, return code and output before returning the
same result to the public validator.

The source-only preflight passed before the HDL job. Its first attempt stopped
on an incomplete copied `verification_tb.vhd` SHA pin; the full pin was
corrected without any HDL launch. The one resource-gated public validation
then passed on its first HDL attempt. The test required at least 12 GiB
MemAvailable and 4 GiB free `/tmp` before launch. The saved
`p4c-neorv32-selected-effective-job-2026-12-12.json` (SHA-256
`529f43df55aa0d394a12eefacd483e8874be3dc66c1e2b08a37e51d572d2f011`)
contains the exact public argv, all raw stage arrays and the structured
validator result:

| Actual GHDL stage | Work library | Count and identity of compiled VHDL inputs | Result |
| --- | --- | --- | --- |
| `-i --std=08` | `neorv32` | 20 pinned CPU sources in authored order | 0 |
| `-i --std=08` | `work` | Selected wrapper, bundled `memory.vhd`, rendered verification top and testbench; hashes `64493e39…`, `a476936d…`, `65dd86ee…`, `b2660b93…` | 0 |
| `-m --std=08 verification_tb` | `work` | Same private work directory | 0 |
| `-r --std=08 verification_tb` | `work` | Same private work directory; emitted VCD path in argv | 0 |

The public command exited zero and returned `status=pass`,
`stage=signature`, `signature_found=true`, `smoke_only=true` and zero directed
transactions. Its reason explicitly says the VHDL signature is smoke-only.
The overall command measured 0.39 seconds and 47,796 KiB peak process RSS.
The retained test-root files totaled 12,575 bytes after the validator removed
its private build directory; this is not a peak build-scratch measurement.
The raw private test root is `/tmp/wrapper-p4c-neorv32-selected-job-run`.

The frozen historical capture used three *unexecuted* commands with one
combined `--work=work` import of CPU sources and overlay. This selected job
used four *executed* commands with CPU sources in `neorv32` and harness in
`work`, plus a different config and wrapper. The exact selected argv and
outcome are now available for a later comparison, but the missing historical
rendered harness and executed outcome still prevent executable equality.
P4-C and CFG-02 remain Open.
