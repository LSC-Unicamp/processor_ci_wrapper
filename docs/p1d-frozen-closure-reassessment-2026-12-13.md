# P1-D frozen-clause reassessment

**Recommendation: close P1-D for its declared supported profiles.** Keep M1
and the other Phase 1/P4 gates at their own current states. This source-only
decision uses the unchanged three frozen P1-D clauses in
`docs/active-phase0-1-2-4-freeze-ledger.md` and Phase 1 §1D in
`processorci_wrapper_roadmap.md`; it adds no criterion or gate ID. No
simulator job, source behavior change or checklist edit was made here.

| Frozen P1-D clause | Evidence and supported boundary | Decision |
| --- | --- | --- |
| Strict assertions and reviewed blackboxing, defines and warnings | Strict SV assertion sentinel fails at runtime while its compatibility control reaches the four-event directed result. Strict VHDL's source assertion mutant fails with `--assert-level=error`, while the positive passes. Exact caller guards exclude `--no-assert`, `--bbox-unsup`, `-Wno-fatal`, unchecked response files and historical defines; warning exceptions require an exact per-run reason. The new same-profile strict four-event receipt uses `-Wall`, only five already reviewed synthetic-fixture warning classes, and no blanket waiver. Its VHDL runtime has `--assert-level=error`. | Met for the declared 32-bit synthetic classic strict SV and default-library/default-generic VHDL-2008 strict profiles. These observations do not certify arbitrary caller flags or external RTL. |
| Per-case timeout, build, image and structured failure evidence | `run_per_test_validation` snapshots each declared instruction/data image before the batch, stages distinct per-case copies and build roots, forwards each case's timeout/cycle limit, and projects `validation-report/v1` into a versioned `per-test-validation/v1` report. The repository-pinned NEORV32 T09 report records a real directed compatibility case with timeout 120, 2000 cycles, distinct image hashes, two accepted/response pairs and `first_failure=null`. Separate synthetic SV smoke/compile-failure and VHDL same-oracle RTL-address-mutant cases demonstrate failure preservation and first mismatch even when a signature/final write survives. | Met for the opt-in per-case route and selected real/synthetic cases. It is not a claim that every ISA test has been ported. |
| Equivalent supported SV and VHDL runtime compared with behavioral expectations | The repository-pinned strict same-profile receipt has one real Verilator compile/run and one real GHDL analysis/elaboration/run in separate roots. Both return `pass` at `directed`, with four accepted and four response events, one completion, `smoke_only=false`, and no first mismatch. Independent expected write/read/signature/final values and normalized observed direction, address, write data and response data agree at all four indexes. Backend cycle counts are retained separately. | Met for one supported 32-bit synthetic classic profile. AXI, AHB, generated final jobs and ISA outcomes remain under P1-A/P4-C/P1-C. |

The strict cross-backend raw report is
[`p1d-strict-cross-backend-directed-2026-12-13.json`](p1d-strict-cross-backend-directed-2026-12-13.json),
SHA-256 `d3ad160d21ad36a2aa0ba5faf6e0a2d5a9dc8e5e62567bfbfb331e071394161b`.
The durable T09 per-case report is
[`p1c-neorv32-t09-per-case-report-2026-12-13.json`](p1c-neorv32-t09-per-case-report-2026-12-13.json),
SHA-256 `e4bc277e80ba1016a0467c7789937890f82f915f213fc11831138f84dbe94f58`.
Both hashes were independently recomputed in this review. The older
`p1d-frozen-clause-closure-review-2026-12-13.md` was correct at its earlier
foundation but predates these two accepted receipts.

Roadmap §1D explicitly allows compatibility mode for problematic external
cores. Selected CV32E40S and PicoRV32 strict jobs stop on source-specific
warnings before runtime; the [CV warning disposition](p1d-strict-cv-warning-disposition-2026-12-13.md)
rejects blanket width, implicit-net and loop waivers. Their real directed
compatibility results must keep that label. Strict real-core runtime is not
an extra P1-D closure criterion, and compatibility results are not being
relabeled strict. Likewise the P4-C final-job equivalence and P1-C directed
ISA breadth remain their separately frozen gates. A dependency's broader
unfinished scope should not silently expand P1-D's accepted profile.

If the coordinator records this recommendation, the P1-D row should name
the supported strict synthetic classic SV/VHDL profile, opt-in isolated
per-case reporting and the explicit external-core compatibility limit. It
should leave the existing frozen acceptance wording and 13-ID denominator
untouched. M1 remains Open while its other Phase 1 gates are Open.
