# P4-A eight-route runtime range after selected AHB guards — 2026-12-14

The [owner decision](p4-declared-support-decision-2026-12-14.md) fixes
the P4-A/B route set to the eight exact [P2-certified public selections](p2-current-tip-route-closure-2026-12-14.md).
Everything else remains callable compatibility or unsupported; an
explicit certification request for an excluded route must fail closed.
This review records the **source-backed maximum claim and the evidence
still missing inside those eight routes** after the selected AHB
[SEQ](p4a-ahb-selected-seq-rejection-2026-12-14.md) and
[size/alignment](p4a-ahb-selected-size-alignment-guard-2026-12-14.md)
corrections. It changes no acceptance clause or public selection.

| Exact route | Source-backed range that could be declared for P4-A | Evidence limit at this tip |
| --- | --- | --- |
| 1 PicoRV32 SV Wishbone Single | Pinned `picorv32_wb` source, 32-bit data, direct checked classic Wishbone endpoint, its selected parameter/plan values and no separate protocol adapter. This is the real core's reachable bus, not arbitrary Wishbone masters ([P2 finite decision](p2-frozen-finite-profile-closure-2026-12-14.md)). | P2 staged verdict is signature smoke. The later [current-candidate masked same-address readback](p4b-eight-route-runtime-topology-decision-2026-12-14.md) improves shared-harness backing evidence; it does not cover all reachable masks, waits, reset and ordering for that selected core ([repeat](p2c-pico-staged-repeat-2026-12-14.md)). |
| 2 VexRiscv SV Wishbone Dual | Pinned `SIMULATION` source and two independent error-free sinks; each original role has 30-bit **word** address, 32-bit data, SEL4, CTI3, BTE2 and ERR input. The wrapper maps word addresses to bytes; the source uses instruction cache-line CTI `010` then `111` and BTE `00` ([shape](p2a-vexriscv-dual-protocol-checkpoint-2026-12-14.md), [first line](p2a-vexriscv-cache-line-checkpoint-2026-12-14.md)). | CTI progression cannot be excluded while retaining the approved real Vex route. The [current selected program](p4b-vex-selected-split-image-requalification-2026-12-14.md) proves separate instruction/data harness images at the same byte address, eight held CTI `010`/`111` data cache-line beats, and two classic IO beats; the earlier [phase run](p4a-vex-public-first-line-phase-2026-12-14.md) checks held instruction sidebands. Other CTI/SEL/stall/reset schedules and ERR behavior remain unqualified. The selected policy uses error-free sinks; an ERR-capable claim needs a separate decision and oracle. |
| 3–4 AHB-Lite Single, SV/VHDL | Exact `ahb32-nonseq-single-okay-v1`: 32-bit, one endpoint, NONSEQ/SINGLE, valid byte at any lane, halfword at even lanes and word at a four-byte boundary. The selected adapters hold WB while ACK is absent, return OKAY for valid requests, and reject live nonzero burst, SEQ/SINGLE and the three size/alignment classes with a bounded non-OKAY response. Unsupported HSIZE values yield no WB request in this selected mode ([source](../internal/ahblite_to_wishbone.sv), [paired source](../internal/ahblite_to_wishbone.vhd)). | The [current public SV/VHDL program](p4a-ahb-selected-one-store-public-requalification-2026-12-14.md) proves a byte-masked write and same-address read from a committed one-word sink, with two delayed ACKs. Earlier generated halfword/alternating, pending reset and negative/recovery cases remain finite companion evidence ([alternating](p1a-ahb-public-alternating-2026-12-13.md), [write/reset](p1a-ahb-public-write-reset-2026-12-13.md)). BUSY/IDLE are ignored by the start predicate rather than error-reported; broader HREADY phase, no-ACK/late-ACK and error timing ranges remain unproved. No WB error input exists. |
| 5–6 AXI4-Lite Single, SV/VHDL | Exact `lite32-serial-okay-cancel-v1`: 32-bit, one endpoint, serial AW/W write or AR read, four WSTRB bits, success response and cooperative cancellation of a pending sink request on reset. The opt-in FSM saves AW and W separately and holds B/R until READY ([SV source](../internal/axi4lite_to_wishbone.sv), [VHDL source](../internal/axi4lite_to_wishbone.vhd), [preflight](../main.py)). | The [current public SV/VHDL program](p4b-axi4lite-single-selected-backed-readback-2026-12-14.md) proves a masked same-address write/read through explicit byte backing and two P2-C promotions per language; pending-write reset/fresh read remains separate ([SV reset](p1a-axi4lite-profiled-single-reset-2026-12-13.md), [VHDL reset](p1a-axi4lite-profiled-vhdl-single-reset-2026-12-13.md)). Other masks, channel-arrival/serialization fairness, repeated requests and reset phases remain finite or direct-only. More concretely, preflight rejects authored `unaligned` support, but live low-address bits on AWADDR/ARADDR still launch raw WB requests in both selected adapters; [current gate review](p4a-eight-route-current-tip-gate-review-2026-12-14.md) records the clause-3 blocker. Untagged old ACK after a fresh launch cannot be identified without a sink contract. |
| 7–8 simple AXI4 Single, SV/VHDL | Exact `simple32-id4-onebeat-okay-v1`: 32-bit data, 4-bit ID, one beat, one selected adapter, split accepted AW/W or AR, four WSTRB bits, held B/R and success-only response. There are no burst/LAST or WB error ports ([profile](p4a-public-simple-axi4-capability-profile-2026-12-13.md), [SV source](../internal/axi4_to_wishbone.sv), [VHDL source](../internal/axi4_to_wishbone.vhd)). | The [current public SV/VHDL program](p2c-simple-axi4-single-stateful-requalification-2026-12-14.md) proves masked same-address backing and held B/R response with two P2-C promotions per language. Earlier one-hot low/high mask and selected reset fixtures are finite companions, not every accepted mask, arrival order, alignment, repeated request or stale ACK identity. Full AXI4 cannot be inferred ([P4 gate review](p4a-frozen-gate-decision-2026-12-13.md)). |

The table's data widths and topologies are fixed by selected observation
and rendered binding. It does **not** turn one or two sink delays into a
maximum stall count: the adapters' selected wait states hold until `ACK`
without a programmed timeout, and the direct Pico/Vex cores also expose
live response inputs. A future supported-stall declaration therefore
needs an explicit sink-response assumption and representative no-ACK,
delayed-ACK and reset schedules for each selected route. A narrower
unstated delay bound cannot be inferred from fixture length. Likewise,
live masks and addresses cannot be excluded solely by a config string
while their pins remain accepted; the selected AHB fix is an example of
the runtime rejection needed for a real exclusion.

The selected Vex run now additionally checks distinct same-address
instruction/data harness images and cache rearm after classic traffic.
The next Vex protocol gap is behavior beyond that fixed program: changed
ACK delays, reset during a request, other SEL/CTI sequences and ERR.
This is not a proven Vex RTL defect. Excluding CTI bursts from route 2
would conflict with its approved real instruction traffic; it would
require removing Vex from the eight routes or a separately checked
bridge/policy.

Remaining clause-3 work also includes precise runtime/selection
exclusions for requested unsupported variants and the documented
compatibility certification failure. The AHB selected guards handle
one family of these exclusions; they do not certify an AHB error
protocol beyond their finite response sequences. The
[earlier feasibility matrix](p4a-eight-route-support-feasibility-2026-12-14.md)
understated the existing generated AHB byte/halfword/alternating and
named VHDL AXI4-Lite reset receipts, corrected here and in the SEQ
checkpoint. No other adapter mutation or HDL run was made for this
range review. The frozen P4-A gate stays **In progress**.
