# P4-C frozen-clause closure for selected AHB Single final jobs

Current source tip `5bd4c54`, with the original closure review at `f134735`,
2026-12-14. This decision uses the unchanged P4-C
criterion in the [13-row freeze ledger](active-phase0-1-2-4-freeze-ledger.md)
and the owner's [Phase 4 comparator decision](p4-declared-support-decision-2026-12-14.md).
The exact declared profile is selected public AHB-Lite Single,
`ahb32-nonseq-single-okay-v1`, with one source-pinned synthetic
`fixture_core` in each of SV and VHDL, 32-bit data/address, checked
identity bus connections and a bundled independent response sink.
This closes the Wrapper effective-job and VHDL response **P4-C gate for that
finite profile**. It makes no P4-A protocol-range, P4-B physical backing,
CPU ISA, other VHDL profile, or global CFG-02 publication claim.

| Frozen P4-C clause | Evidence at the exact declared profile | Decision |
| --- | --- | --- |
| (1) Actual prepared final SV/VHDL jobs versus frozen inputs/argv; classify intentional differences. | The [current selected-source AHB receipt](p4c-ahb-prepared-current-tip-2026-12-14.json), SHA-256 `2dc326fa438d790d32b1f753ab9cdfbb0facbee9b27e86f463c200957ebc4e79`, contains two `wrapper-effective-job/v1` manifests from real public `main.build_wrapper(..., selected_adapter_validate=True)` staging and validation. Ordered four-file compile inputs, `work` library for VHDL, wrapper/source/config/adapter/bench SHA-256, tools, flags/macros, selected connections/generics, no memory image, cwd, normalized executed argv, return codes and verdicts are pinned. SV Verilator returned `[0, 0]`; VHDL GHDL returned `[0, 0, 0]`. The [older executed AHB receipt](p4c-ahb-prepared-final-jobs-2026-12-14.json) remains a historical `7209868` pin. Between receipts, only selected adapter source bytes changed among compile inputs: SV `a8c0e230…` → `a4a642e3…`, VHDL `4d95535f…` → `7b29b14b…`; the current guards reject selected SEQ and invalid size/alignment. Normalized public argv, staged wrapper digests, core/config/bench bytes and positive verdicts stayed equal. The [frozen five-case API baseline](legacy-wrapper-effective-input-baseline.json) has no same-core AHB row and `commands_executed=false`, so no AHB token equality or historical final-job result is inferred. Its named Ibex/F03x comparator shapes are separately classified by the [actual prepared-job checkpoint](p4c-prepared-effective-job-checkpoint-2026-12-14.md): Ibex changes 58 to 65 sources, order at index 30, includes and two CFLAGS; F03x's three executed argv lists match the captured shape after private-path normalization and removal of `--latches`/`-DPIPELINED_WISHBONE`, with the boolean generic forwarded. These are comparison evidence at their own pins, not AHB-equivalent executions. | **Met under the owner's unavailable-equality interpretation.** The current AHB final jobs are executed and versioned; the frozen record is compared only where its captured input/argv shape is meaningful, and all noncomparable history is explicitly unavailable. |
| (2) VHDL library/generic and selected typed connections compile and execute with positive and negative response evidence. | The selected generated VHDL wrapper is byte-pinned at SHA `7463735b…`, imports in `work`, sets `HOLD_SINGLE_REQUEST`, `REQUIRE_VALID_HTRANS`, `SINGLE_ONLY_RUNTIME_GUARD` true, and binds source-observed `HRDATA`, `HREADY`, `HRESP` to the adapter response nets. During the **current** staged public candidate, the independent final-harness bench compiled the current `7b29b14b…` adapter with identical core/wrapper/bench SHA values once and ran `CORRUPT=false/true`; only that runtime generic changed. One held read at `0x1040` was sampled on three wait edges and received one ACK/response. The positive word `A5C31D72` completed at 55 ns with return 0. The one-bit mutant `A5C31D73` first mismatched response event 0's value and raised the core assertion at 55 ns with return 1. The public fixed validator's pass marker is kept separate from this oracle. | **Met for this current VHDL final-job identity and one bounded response schedule.** No other adapter, stall pattern or memory-state behavior is inferred. |
| (3) Source/config unchanged; unsupported or unavailable equality reported honestly. | At `5bd4c54`, both public jobs' canonical source/config/adapter SHA dictionaries match before and after generation. For both current VHDL response variants, all four compiled input digests match before and after each run; promotion preserves the staged candidate SHA. The script preflights 12 GiB available memory, 4 GiB free scratch, source pins, and isolated roots, and Verilator builds with `-j 1`. The frozen comparator remains captured-only; live Ibex overlay drift and T02x config drift remain explicit blockers for fresh same-core replay. | **Met for the pinned current AHB jobs.** There is no assertion of atomic hash-to-tool-read identity for arbitrary external mutable inputs or equality for excluded legacy jobs. |

The P4-C declared profile is narrower than the eight-route P4-A/P4-B
support set because this gate asks for representative effective SV/VHDL
jobs and a selected VHDL response comparison. Its two language jobs are
both members of that eight-route set. Other callable legacy/default,
custom/overlay, named Dual and unselected routes are outside the owner's
declared P4 support claim. F03x's prior simulation-only scope decision
and the NEORV32 model-free data-word 5→6 pair retain their earlier evidence
levels; neither is silently promoted into this AHB closure. In particular,
the frozen API capture does **not** prove historical final-job equality.

The [AHB receipt's original checkpoint](p4c-ahb-prepared-final-response-pair-2026-12-14.md)
left P4-C Open before this independent frozen-clause review. This decision
supersedes only that status for the exact profile above. P4-A and P4-B
remain Open, and WRAP-02 is not closed by P4-C alone.

Source-only review of the older closure receipt ran:

```text
python -m pytest -q tests/test_p4c_ahb_prepared_final_jobs.py \
  tests/test_p4c_prepared_job_checkpoint.py \
  tests/test_p4c_f03x_effective_job_manifest.py
7 passed, 1 optional HDL replay skipped
```

The original closure review made no new HDL run. This current-source
requalification executed the bounded jobs above; no frozen-checklist edit
was made.

The current adapter requalification ran the same bounded script from
`5bd4c54` with 13.86 GiB `MemAvailable` and 5.34 GiB free `/tmp` at
preflight. Its [source-only replay](../tests/test_p4c_ahb_current_tip_requalification.py)
passed 2 tests. The current exact source/argv/outcome delta is recorded in
the [requalification checkpoint](p4c-ahb-current-tip-requalification-2026-12-14.md).

## Later current-source requalification at `eada47f`

The selected AHB Single programs and public sinks changed at `9dd572f` to
perform a masked write and same-address readback. The old read-only
response-pair receipt above remains historical at its own source pins. The
[new executed current-source receipt](p4c-ahb-prepared-stateful-tip-2026-12-14.json)
records fresh actual prepared SV/VHDL final jobs with the new source/sink
hashes, unchanged selected adapter/config/candidate and ordered argv paths,
and a new independently compiled VHDL pair on the current staged candidate.
The write/readback positive completed, while a one-bit response mutant failed
at its first data value; pair compile inputs were identical before and after
both variants and only runtime `CORRUPT` changed. The [checkpoint](p4c-ahb-stateful-tip-requalification-2026-12-14.md)
classifies every delta from the `5bd4c54` receipt and preserves the frozen
API capture as historical argv-only, without a final-job equality claim.
This sustains **Closed** for the same finite P4-C profile on current selected
source. P4-A/P4-B, parent WRAP-02 and CFG-02 publication remain separate.
