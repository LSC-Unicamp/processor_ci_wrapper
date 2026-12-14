# P4-A eight-route frozen-clause review — 2026-12-14

This review starts from `c32b54d`. It applies the unchanged three
P4-A clauses in the [freeze ledger](active-phase0-1-2-4-freeze-ledger.md)
to the owner's [eight selected P2 route types](p4-declared-support-decision-2026-12-14.md).
It uses the [corrected gate reading](p4-frozen-gate-assumption-audit-2026-12-14.md):
representative independent protocol cases cover the finite declared width,
topology and stall behavior; exhaustive mask values and every interleaving
are not new acceptance clauses. The earlier [gate review](p4a-eight-route-current-tip-gate-review-2026-12-14.md)
is historical before the selected AXI4-Lite alignment correction. This
review neither changes the frozen checklist nor broadens the eight routes.

## Exact support and sink assumptions

| Route | Supported request and response boundary | Independent acceptance, stall and phase evidence |
| --- | --- | --- |
| PicoRV32 SV Wishbone Single | Pinned real `picorv32_wb`, checked direct 32-bit classic bus binding, one shared harness endpoint. No adapter translation. | The [current-candidate masked-memory run](p4b-eight-route-runtime-topology-decision-2026-12-14.md) reconciles 50 accepted and 50 completed CORE events with the independent edge monitor, including byte store and readback. The [classic response contract](p1a-classic-response-accepted-reconciliation-2026-12-13.md) checks held request, ACK and no unsolicited completion, without using the CPU signature as a protocol oracle. |
| VexRiscv SV Wishbone Dual SIMULATION | Pinned real CPU with two 32-bit word-addressed role endpoints, byte-address shift, SEL4, emitted CTI/BTE, and an explicit error-free sink policy. | The [current split-image public run](p4b-vex-selected-split-image-requalification-2026-12-14.md) uses independent instruction and data sinks at the same byte address, checks eight held CTI `010`/`111` data cache-line beats, two classic IO beats and source-bound word-to-byte translation. The [first-line phase run](p4a-vex-public-first-line-phase-2026-12-14.md) checks the instruction sidebands. No general ERR-capable sink is declared. |
| AHB-Lite Single SV/VHDL | Exact `ahb32-nonseq-single-okay-v1`: 32-bit, NONSEQ/SINGLE, byte/halfword/word at valid alignment, held WB request until ACK, bounded OKAY or selected rejection response. | The [current public masked write/readback](p4a-ahb-selected-one-store-public-requalification-2026-12-14.md), [three-transfer alternating pair](p1a-ahb-public-alternating-2026-12-13.md), and [pending write/reset pair](p1a-ahb-public-write-reset-2026-12-13.md) check address/data phase, HREADY, lane selection, request/ACK counts and independent responses in both languages. The [no-ACK hold](p4a-ahb-vhdl-no-ack-hold-2026-12-12.md) supplies an additional bounded stall check. |
| AXI4-Lite Single SV/VHDL | Exact `lite32-serial-okay-cancel-v1`: 32-bit, serial split AW/W or AR, four WSTRB bits, held B/R, cooperative sink cancellation on reset. | [Current stateful public repeats](p4b-axi4lite-single-selected-backed-readback-2026-12-14.md) check masked same-address write/readback in both languages. The [current-source write-ordering pair](../tests/test_p4a_axi4lite_write_ordering.py) and [VHDL counterpart](../tests/test_p4a_axi4lite_vhdl_write_ordering.py) run W-before-AW and simultaneous AW/W with the selected alignment guard enabled, one delayed independent WB response, exact handshakes and held B response. [Selected reset controls](p1a-axi4lite-profiled-single-reset-2026-12-13.md) and [public read-first control](p4a-axi4lite-public-sv-core-read-first-checkpoint-2026-12-12.md) cover reset and opposite channel order. |
| Simple one-beat AXI4 Single SV/VHDL | Exact `simple32-id4-onebeat-okay-v1`: 32-bit, four-bit ID, one beat, aligned AW/W or AR, success response and held B/R. Full AXI4 burst/LAST/error is outside the selected adapter. | [Current public stateful repeats](p2c-simple-axi4-single-stateful-requalification-2026-12-14.md) check masked readback in both languages. [Selected mask controls](p4a-simple-sv-single-masks-checkpoint-2026-12-13.md) and [VHDL mask sequence](p4a-simple-vhdl-single-mask-sequence-checkpoint-2026-12-13.md) check low/high lanes, IDs and consecutive traffic at their historical pins. The [Single reset receipts](p1a-simple-axi4-current-pin-requalification-2026-12-13.md) and [SV](../tests/test_p4a_simple_axi4_sv_accepted_handshake.py)/[VHDL](../tests/test_p4a_simple_axi4_vhdl_accepted_handshake.py) accepted-handshake fixtures check AW-first and W-first, delayed WB, held B/R and recovery at their historical pins. [The selected alignment guard](p4a-simple-axi4-single-alignment-guard-2026-12-14.md) is the current-source invalid-address and fresh aligned recovery check. |

These are the supported widths and topologies, not arbitrary width or bus
conversions. The selected sinks acknowledge eventually after bounded
delay; the cited fixtures include immediate/changed, delayed, held and
reset-canceled request cases as applicable. The RTL's wait states have no
programmed maximum ACK delay. A finite test does not establish a maximum
stall count or claim behavior from an untagged old ACK after a fresh
request. The selected cooperative cancellation contract requires the sink
to withdraw the old ACK.

## Three frozen clauses

1. **Declared adapter acceptance.** The table states the exact supported
   variants and independent acceptance evidence. Pico and Vex have direct
   Wishbone-style bindings, so their P4-A work is direct-mapping and phase
   audit, not an invented adapter qualification. The named AHB, AXI4-Lite
   and simple AXI4 Single adapters have checked 32-bit public executions in
   both languages at the current selected source pins. The earlier
   [P1-A finite-profile decision](p1a-frozen-clause-decision-2026-12-13.md)
   supplies matching monitor and response evidence; later selected stateful
   repeats requalify changed fixture sources.
2. **ISA-independent phase and order.** Each generated adapter fixture uses
   an independent sink and a synthetic master; response counts, held fields,
   phase/order and first mismatch are observed at the bus. Pico and Vex use
   real cores, but their cited independent endpoint/monitor checks judge
   protocol events rather than an ISA signature. Their core program only
   supplies legal bus traffic at pinned source identities.
3. **Unsupported features.** The named [AHB runtime guards](p4a-ahb-selected-size-alignment-guard-2026-12-14.md)
   reject live burst/SEQ and invalid size/alignment without WB launch. The
   named [AXI4-Lite alignment guard](p4a-axi4lite-single-alignment-guard-2026-12-14.md)
   rejects live unaligned AW/AR with held SLVERR, no WB request and aligned
   recovery; its authored profile rejects unsupported capabilities. The
   [simple AXI4 capability](p4a-public-simple-axi4-capability-profile-2026-12-13.md)
   rejects explicit burst/LAST/error/width requests and extra source ports;
   its selected ports cannot represent those features. The selected
   [simple AXI4 alignment guard](p4a-simple-axi4-single-alignment-guard-2026-12-14.md)
   rejects live unaligned AW/AR with held SLVERR, no WB request and fresh
   aligned recovery; authored unaligned requests fail preflight. Vex requires the
   exact error-free sink policy. Pico has no custom adapter. Named AXI Dual,
   unselected legacy/default/custom/model routes remain compatibility or
   unsupported; an explicit request for selected certification must use the
   exact route options and preflight, while ordinary legacy commands retain
   their documented compatibility behavior.

The current adapter source SHA-256 pins are SV/VHDL AHB
`a4a642e3ab0aa94f13ebdd135855ffa0d98cd96ba46f2096e61f1144b02c2561` /
`7b29b14b49fea7906d8c9b6b1e367079c6f8462b17df480bd909931d215080ba`,
AXI4-Lite `f239f2b687ba6e43b3d58a0581521e62a6bef857c34bd8d9ba0ebd6fcc837cca` /
`ca5e2a21208703d514f8ac23d8475e7b977d6aa03dd6ea9fe4605c9a1db3a3e9`,
and simple AXI4 `c882acb3ef8e5d0188de4fc14c2272b6c3b3d315f0447317f014988e0c5d1fdc` /
`138585911aab4a9e51264c3b1d563243e984f48ce4b87d37a0ff3e06a7e8c551`.
The base evidence review reuses the linked checkpoints at their own exact
run pins and historical limits. The ordering replays below were run before
the simple alignment guard; its checkpoint supplies the new current-source
HDL execution.

## Current-source AXI4-Lite ordering requalification

The older direct W-before-AW and simultaneous AW/W receipts pinned adapter
bytes before the selected alignment guard and instantiated that guard off.
Those executions alone cannot certify current selected bytes. The two
existing direct ordering tests were narrowly re-pinned to the current SV
`f239f2b6…` and VHDL `ca5e2a21…` sources, explicitly enabled
`SINGLE_ALIGNED_ADDR_GUARD`, and changed their two test addresses from
unaligned `0xCAFE`/`0xBEEF` to aligned `0xCAFC`/`0xBEEC`. The collector,
payload, handshake and independent sink assertions remain in place. Both
tests compile one adapter and run the W-first and same-cycle scenarios
against two stable pre-ACK WB samples, then check exactly one B response
held under backpressure. This is the selected 32-bit aligned live range;
the [separate alignment checkpoint](p4a-axi4lite-single-alignment-guard-2026-12-14.md)
covers the rejected unaligned range. The earlier P1-A decision's W-first
exclusion is historical for its older selected evidence, not a restriction
that the current selected adapter enforces.
The public preflight still rejects an authored `w_before_aw` metadata key;
that is a schema/request boundary, not a live protocol guard. The selected
adapter accepts legal W-first traffic, and this focused run checks it.

Resource preflight measured 14,601,828 KiB `MemAvailable` and
5,225,762,816 free bytes under `/tmp`, above the coordinated 12 GiB/4 GiB
thresholds. `MAKEFLAGS=-j1 timeout 180 python3 -m pytest -q
tests/test_p4a_axi4lite_write_ordering.py` passed 1/1 in 5.04 seconds,
with one Verilator compile and two scenario runs. `MAKEFLAGS=-j1 timeout 90
python3 -m pytest -q tests/test_p4a_axi4lite_vhdl_write_ordering.py` passed
1/1 in 0.10 seconds, with one GHDL analysis/elaboration and two runs.
Python syntax and diff checks passed before the runs.

## Current-source simple AXI4 W-first acceptance

The selected simple adapters accept W before AW as a live request order,
while the prior generated fixture exercised AW first. The existing
accepted-handshake fixtures were extended with one W-first variant per
language without changing the selected adapter or public profile. Each
independent sink sees no WB request after the W-only handshake; after the
later AW handshake it sees one checked 32-bit write with ID `5`, address
`0x1000`, data `0xA1B2C3D4`, mask `D`, two stable pre-ACK samples and one
ACK. B stays valid under backpressure and retires once, then the existing
read phase completes with one checked response. Their original AW-first
variant remains in the same focused test, so both orders run against one
compiled adapter per language. The selected source SHA-256 values for that historical run were SV
`38a177241810e0a5bf231b3128834aff6315f396408e19fd1c350730c431255d`
and VHDL
`00cee624907a333161aa1b5709f35a0d1b72b32c966cdac654cfc8ee415ddf08`.

Preflight measured 14,336,588 KiB `MemAvailable` and 5,218,242,560 bytes
free under `/tmp`. `MAKEFLAGS=-j1 timeout 180 python3 -m pytest -q
tests/test_p4a_simple_axi4_sv_accepted_handshake.py` passed 1/1 in 5.10 s
with one Verilator compile and two short runs; the matching VHDL command
using `timeout 90` passed 1/1 in 0.11 s with one GHDL
analysis/elaboration and two runs. Source hashes matched before and after
execution. This is one principal accepted-order boundary, not a general
fairness or all-interleavings claim.

**Review recommendation:** The selected alignment guard removes the concrete
unaligned live request leak in the named simple AXI4 Single routes. The old
direct ordering receipts remain pinned to their old source, while current
source guard behavior and public promotions have been requalified. Independent
review and the broader active test pin audit precede any P4-A ledger change.
No broad AXI4, arbitrary core,
additional width, error sink, stale-ACK identity or excluded-route
certification follows. P4-B and parent Phase 4 remain separate.
