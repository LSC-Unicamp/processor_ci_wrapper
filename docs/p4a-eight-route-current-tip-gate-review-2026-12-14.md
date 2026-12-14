# P4-A current-tip eight-route gate review — 2026-12-14

Foundation: Wrapper `e06f9c7`. The owner-approved support set is exactly the
eight [P2-certified public routes](p2-current-tip-route-closure-2026-12-14.md),
with the named AHB Single, AXI4-Lite Single and simple AXI4 Single profiles
in SV/VHDL, plus pinned PicoRV32 SV Wishbone Single and VexRiscv SV
Wishbone Dual SIMULATION. Named AXI Dual and other callable
legacy/default/custom/model paths remain compatibility or unsupported.
This review changes neither that decision nor the frozen P4-A clauses.
This is a historical verdict at `e06f9c7`: the selected AXI4-Lite live
alignment defect in clause 3 was later corrected and requalified in the
[named Single guard checkpoint](p4a-axi4lite-single-alignment-guard-2026-12-14.md).
The [later frozen-gate audit](p4-frozen-gate-assumption-audit-2026-12-14.md)
governs how remaining evidence is judged; P4-A is still Open.
The [runtime range](p4a-eight-route-runtime-range-after-ahb-guards-2026-12-14.md)
is updated for the integrated AHB, AXI4-Lite, simple AXI4 and Vex
program replacements. Their earlier source-pinned receipts remain
historical; the current programs and P2 requalifications are cited in
the updated table.

## Verdict against each frozen acceptance clause

| Frozen P4-A clause | Current evidence and verdict |
| --- | --- |
| 1. Each declared supported adapter passes original protocol acceptance across supported widths, topologies and stalls | **Open.** The eight route types have checked 32-bit Single or exact Vex Dual bindings and finite delayed-response executions. The current AHB, AXI4-Lite and simple AXI4 Single programs now prove masked same-address write/readback against stateful sinks; Vex proves separate same-address instruction/data harness images and a fixed CTI cache-line schedule. Pico has a current-candidate masked shared-harness run. Those jobs do not establish all live masks, accepted channel arrivals, changed-request phases, variable or indefinite waits, and reset interleavings that the selected interfaces can present. No wider width is declared by these eight routes; fixed width alone does not supply the remaining timing evidence. |
| 2. Request/response channel, phase and ordering independently checked from CPU ISA | **Open.** The independent AHB and AXI sinks check their fixed handshakes, delayed ACKs, held responses and backing updates without relying on a CPU signature. Vex's two independent role sinks check its fixed CTI/BTE phases and byte-address translation. The Pico shared-harness run checks one masked readback. The source-backed range table identifies outstanding channel arrival, AHB HREADY/data phase, CTI/SEL, stale ACK and reset schedules. The fixed program does not stand for every live sequence admitted at each interface. |
| 3. Partial or unsupported custom features fail explicitly | **Fail on a concrete selected route.** The named AXI4-Lite Single profile rejects authored `unaligned` capability before generation, yet its SV and VHDL selected runtime branches issue a WB request for a live unaligned AWADDR or ARADDR without a response or alignment guard. The exact 32-bit selected memory receipt verifies four-byte aligned word access, not live rejection. The AHB selected runtime guards already reject active burst, SEQ and invalid size/alignment. The simple AXI4 profile rejects authored burst/LAST/error requests and has no such ports. These other boundaries do not repair the AXI4-Lite leak. |

The P4-A ledger status remains **In progress**. It cannot close on the
eight types at this tip, even if the finite source-pinned programs pass.

## Smallest source-proven fail-open defect

`main.py` `_preflight_decoupled_write_opt_in` includes `unaligned` in its
rejected authored capabilities for the selected AXI4-Lite opt-in. In the
SV selected branch, an accepted write copies `saved_awaddr` or live
`AWADDR` into `wb_adr_o`, and an accepted read copies `ARADDR`; both
assert WB CYC/STB without testing low address bits. The VHDL `decoupled`
branch likewise copies `saved_awaddr` or `ARADDR` and asserts WB CYC/STB.
The public named Single route selects these branches. The selected
fixed programs use aligned `0x1040`, so their successful receipts do
not exercise the unsupported live address. This is a source-level
counterexample to explicit runtime exclusion, not a claim that an
existing run observed a misaligned response.

A bounded selected-only correction needs an exact named Single guard
defaulted off in both adapters, forwarded only for
`lite32-serial-okay-cancel-v1` Single in `main.py` and
`core/make_wrapper.py`, and checked in both rendered adapter receipts.
An accepted misaligned write must collect AW/W as required, emit **no WB
request**, return one held SLVERR B response, and recover for a fresh
aligned write. A misaligned read needs the same no-WB and held SLVERR R
behavior followed by aligned recovery; reset must clear an outstanding
error response. The exact response timing and its interaction with
simultaneous channels must be checked by an independent master/sink
before changing the production branch. Unprofiled true, Dual
compatibility, omitted/false and legacy bytes must retain their current
behavior.

This correction exceeds the present one-check budget. `DECOUPLED_WRITE_OPT_IN`
is shared with unprofiled true and Dual compatibility, so changing that
branch directly would silently change excluded routes. A new parameter
changes both adapter source digests. At this tip those digests are pinned
in 31 SV and 23 VHDL `core/` or `tests/` Python files, including the
SV Dual validator in `core/hdl_process.py`. A named Single forwarding
change also changes both generated candidate hashes, the staged
validator pins, and strict rendered-parameter receipts. Replacing all
historical source pins without running their affected checks would
misrepresent those certificates. No production edit or HDL run was made
for this review; the required correction and directly implicated P2
requalification remain a separate high-risk slice.
