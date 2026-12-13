# Phase 1 P1-C and M1 frozen-clause closure — 2026-12-13

**Decision: Closed for the declared selected finite 32-bit profiles.** This
applies the original Phase 1 §1C, M1 and T01–T09 wording, with the unchanged
13-ID denominator. The accepted Wrapper-local candidate matrix takes an
explicit regular candidate file and SHA-256, uses separate case roots, and
returns `directed`, `failed` or `unsupported` with a first mismatch. Each
selected positive has a source-pinned real simulator receipt, a response and
accepted-event reconciliation, an independent workload plan, explicit
completion, and final register or memory-visible results. The old signature
store remains `smoke_only` until those checks pass. ACT is reserved for later
ProcessorCI tests and supplies no required runner in this decision.

| Frozen case | Selected applicable profile and evidence |
| --- | --- |
| T01 reset/restart | PicoRV32 32-bit Single: [private HDL reset-write guard and live matrix case](p1c-small-matrix-reset-guard-checkpoint-2026-12-13.md) observe initial held reset and two reassertion edges, reject a reset-time write, and require both complete fetch/data/terminal epochs. |
| T02 fetch base | PicoRV32 Single: [zero-base fetch](p1c-pico-fetch-small-checkpoint-2026-12-13.md) and [nonzero `PROGADDR_RESET=0x80`](p1c-pico-fetch-nonzero-checkpoint-2026-12-13.md) require exact six instruction words, addresses and final state. |
| T03 stores and ALU | PicoRV32 Single: [signed ALU/RAW candidate](p1c-pico-alu-raw-live-qualification-2026-12-13.md) and [negative-operand shift check](p1c-pico-signed-srai-2026-12-13.md) require distinct SW values, ADD/ADDI/SUB/shifts/logical dependencies, readback and terminal GPRs. |
| T04 loads and RAW | PicoRV32 Single: [small subword run](p1c-pico-subword-small-checkpoint-2026-12-13.md) checks LW, LB/LBU/LH/LHU signed and unsigned results, dependent copy and repeated readback. |
| T05 byte masks | The same small subword run checks SB select `2`, SH select `C`, preserved adjacent bytes and final `0x8765ff44` at `0x100` and `0x104`. |
| T06 control | PicoRV32 Single: [corrected small control run](p1c-pico-control-small-corrected-2026-12-13.md) checks backward/taken/not-taken branches, forward JAL, backward JALR, allowed read-only lookahead, no wrong-path store, loop completion and terminal GPRs. The [first failed attempt](p1c-pico-control-small-first-attempt-2026-12-13.md) remains separate. |
| T07 fixed waits | PicoRV32 Single: [fixed 1, 2 and 5-cycle receipts](p1c-pico-small-wait-schedules-2026-12-13.md) require each selected ACK edge, held request, one completion and the same final architecture. |
| T08 seeded waits | The same selected program repeats seed 2 on one compiled binary with byte-identical trace; seed 23 changes the wait sequence while preserving DATA and terminal GPR state. Each seeded run drew waits **1–10**. The separately accepted immediate profile covers **zero**; no seeded zero draw is claimed. |
| T09 split backing | NEORV32 32-bit split: [fresh selected VHDL candidate route](p1c-t09-fresh-candidate-route-2026-12-13.md) requires a CORE fetch and ordered DATA read/write ACKs, then final completion; a DATA-image mutation changes the result while the CORE image stays fixed. |

T01–T08 apply to the selected PicoRV32 unified Single fixture. T09 targets
the selected NEORV32 Dual separate-image fixture. The [matrix route](p1c-small-candidate-matrix-completion-2026-12-13.md)
accepts these explicit profiles and rejects unsupported options. One fresh
T01 run passed through the expanded matrix itself; the already accepted
fresh per-case receipts and the earlier real SV/VHDL matrix pair establish
the other execution paths without repeating every HDL job. The feature
checkpoint reran 37 directly implicated pure cases, with the separate T09
real GHDL test deselected because its pinned fresh run already passed.

The frozen two-broken-wrapper clause is met by [two small, separate
faults](p1c-pico-small-mutants-checkpoint-2026-12-13.md), independent of
ACT. The exact mask-corrupting and read-input-corrupting candidates each
passed a **fresh** old ADDI→SW signature smoke run with 11 paired responses.
Each then completed the same small RV32I subword program with 71 paired
responses and a `0x3c=5` signature, yet failed the directed oracle at a
different first externally visible operation and finished with a distinct
wrong x11/readback/memory value. The first invalid image-switch attempts
were classified and excluded; compile-time memory selection required fresh
smoke builds. This satisfies the two-case interpretation without relying on
a signature-only result or the historical CV32E40S ACT examples.

**Qualification limit:** This closes the Wrapper's Phase 1 behavioral gate
for the named source-pinned candidate, bus, memory and workload profiles.
The private Pico bridge and selected NEORV32 fixture are not a blanket pass
for generated wrappers, other cores, wider bus variants, arbitrary reset or
backpressure schedules, or all ISA programs. The public generator does not
promote unprofiled outputs to `directed`. Phase 2 typed mapping and Phase 4
adapter/topology/effective-job gates remain open. P1-A, P1-B and P1-D retain
their own selected-profile closure decisions; together with this P1-C
decision, parent Phase 1 and M1 are Closed at those exact boundaries. The
frozen checklist and its original criteria are unchanged.
