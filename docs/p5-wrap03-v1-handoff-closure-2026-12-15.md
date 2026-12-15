# Phase 5 / WRAP-03 v1 handoff and closure

**Decision.** The owner approved Wrapper integration report/reference v1 and
one capture of an existing directed profile under a neutral effective job.
Phase 5 and WRAP-03 close for this finite report and handoff boundary. This
does not add an ISA test workload, assert ISA support, certify a new public
route, or run NTV, Inspector or ProcessorCI Tests.

## Executed directed profile

The selected profile is the existing P1-C NEORV32 T09 split instruction/data
response check. The [neutral core config](../tests/fixtures/p5_neorv32_directed/neorv32.json)
selects the pinned 20-file GHDL source list, the same [generated wrapper](../tests/fixtures/p4c_neorv32_selected_wrapper.vhd)
at SHA-256 `64493e39…`, the exact three-word instruction image and one-word
data image, GHDL 2008 and library `neorv32`, 2,000 cycles and 120 seconds.
Its effective-job digest is
`4299074bf01445a5d84117ca951938488e3ae5501d6ae5058dda4b69dbda55fb`.
The selected profile adds the existing `dual_separate` harness contract and
two-event T09 ACK oracle to that neutral job; the report names both additions
instead of implying they were fields in the shared effective-job digest.

The [raw saved execution](p5-neorv32-directed-neutral-final-2026-12-15.json)
records four successful GHDL commands and one passing per-test case. The
independent ACK report has a read at address 0 returning 5 at cycle 11, then
a write of 5 to address `0x3c` at cycle 17, each with one response; the
harness then records signature and completion. The directed validator reports
accepted=2, response=2, completion=1, and no first mismatch. Its retained
[ACK report](evidence/p5/neorv32-t09-ack-report-e0a387844abc.txt),
[VCD](evidence/p5/neorv32-t09-waveform-86ea3a965229.vcd), and
[per-test receipt](evidence/p5/neorv32-t09-per-test-ec9577ff6a1a.json)
are pinned in the new [immutable integration report](evidence/p5/report-6134ecd361170ef819067b318a053093ed958d33eb7d38cb06b403a54e483a7f.json).
The report's [typed reference](evidence/p5/reference-263cde09b7c9599eb11baccfddcbcfeb6ba03fe10f853de47b504955aa9b97d7.json)
has status `directed`. The source-only [interface evidence](evidence/p5/neorv32-t09-interface.json)
pins the 13 exact Processor port associations, two explicit open outputs,
separate instruction/data external roles and `physical_storage=unknown`.
This selected native/Custom route remains **compatibility**; its report is
not a P2 certificate or a claim about other core wrappers.

The three earlier Ibex/NEORV32 [saved-execution reports](p5-wrap03-integration-report-checkpoint-2026-12-15.md)
remain at `smoke`. They retain their exact effective jobs and selected
inputs, but lack a directed workload. No smoke result is upgraded by this
new T09 result.

## Approved v1 consumer contract

`core.reporting.integration.publish_saved_validation` creates an immutable,
content-addressed `processorci-wrapper-integration` JSON report and
`processorci-wrapper-reference` JSON reference at schema version `1.0.0`.
The report separates `status` (`smoke`, `directed`, or `failed`), selected
inputs, authored ISA claim provenance, neutral effective-job/source digests,
exact command argv and return codes, validation profile, expected and
observed transactions, artifacts, per-test status, interface evidence,
first failure and provenance. A missing ISA claim remains null; Wrapper
never promotes one to validated ISA support. `tests_package_id` remains null
when ProcessorCI Tests did not run.

Failure cause is `none` for passing evidence and `unknown` for an unreviewed
failure. `wrapper_mapping`, `bus_protocol`, `harness_or_environment`, or
`core_behavior` requires
a separately pinned `wrapper-failure-review/v1` artifact with a matching
first-failure hash and an allowed review basis. This keeps a compiler error
or failed signature from being relabeled as a core fault. The raw first
failure stage, reason, output tails and structured first mismatch remain
available for later repair. No real failure in this selected capture receives
a guessed cause.

NTV, Inspector and Tests receive the same reference path and use
`python -m core.reporting.integration_cli verify` or the typed
`verify_reference` API with their **own** expected effective-job digest,
config SHA-256, source revision and wrapper SHA-256. The verifier checks
report/reference IDs, all selected source and image bytes, the original
receipt, include tree, and retained artifacts. The expected identity must
come from the consumer's selected job, not from the reference itself. For
the directed T09 reference, the identity is:

| Field | Expected value |
| --- | --- |
| Effective job | `4299074bf01445a5d84117ca951938488e3ae5501d6ae5058dda4b69dbda55fb` |
| Config SHA-256 | `d6ffeac7d33089ab4677324d1882c355329dd7f3c81f34ef6ade2a1d06d636f4` |
| Source revision | `352535060d629fe2d268020e85b7959b83774581` |
| Wrapper SHA-256 | `64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c` |

Verification succeeded for each of `ntv`, `inspector` and `tests` using
those independent arguments. A synthetic selected-input mutation, wrong
consumer identity, altered report, changed saved receipt, and altered
retained artifact fail closed. These references are delivered by this
document and the versioned CLI/API; no downstream repository was edited.

## Gate review

The first frozen Phase 5 item is met by the selected neutral jobs, exact
images, T09 expected events, completion and timeout in the reports. The
second is met by immutable content-addressed reports and retained directed
artifacts. The third is met by conservative `unknown` attribution, the
review-gated cause vocabulary and preserved first failure. The fourth is
met by the approved v1 reference and stale-digest verifier for all three
named consumers. The four items and WRAP-03 close without changing the
13-row P0/P1/P2/P4 denominator or any earlier route certification.

Focused report, neutral route, existing directed matrix and saved-receipt checks passed
**23 tests** before the final documentation review. The GHDL capture used
one directed profile; no ISA-specific workload was added. A preliminary
local run of that same profile was discarded while tightening the input pins;
the final receipt and retained artifacts above are the published capture.
