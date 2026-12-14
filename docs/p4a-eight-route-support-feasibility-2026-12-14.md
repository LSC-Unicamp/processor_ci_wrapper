# P4-A declared support and closure feasibility — 2026-12-14

Source and evidence review at Wrapper foundation `2b989a3`. The [current
Phase 2 decision](p2-current-tip-route-closure-2026-12-14.md) certifies
**eight exact public profiles**. P4-A has a separate unchanged frozen
[three-clause acceptance row](active-phase0-1-2-4-freeze-ledger.md):
supported adapters must pass protocol acceptance across their declared
widths, topologies and stalls; request/response phase and order must be
checked independently of CPU ISA; partial/unsupported custom features must
fail explicitly. The [implementation plan](wrapper-phase-closure-implementation-plan-2026-12-13.md)
also asks for a source-backed adapter support declaration, independent
master/sink checks through public generated wrappers and rejection of
unsupported burst/LAST/error/width requests. This document inventories
existing evidence; it does not add a support claim or a test requirement.

## Exactly eight Phase 2 certified routes and their P4 hardware

| # | Exact public selection at this tip | Actual P4 route and current qualification boundary |
| --- | --- | --- |
| 1 | PicoRV32 SV Wishbone Single, pinned typed direct plan and `typed_sv_direct_validate` | Direct 32-bit classic Wishbone endpoint; **no `internal/*_to_wishbone` adapter**. The staged P2 job is signature smoke; the separate bounded generated-wrapper delayed response remains finite ([P2 decision](p2-frozen-finite-profile-closure-2026-12-14.md), [repeat](p2c-pico-staged-repeat-2026-12-14.md)). |
| 2 | VexRiscv SV Wishbone Dual with `SIMULATION`, strict selected binding, `error-free-sink-v1` and `vexriscv_dual_validate` | Direct two-endpoint Wishbone-style path, not an AXI adapter. Original source has 30-bit **word** addresses, 32-bit data, four SEL bits, CTI/BTE and ERR per role; selected wrapper converts address to byte form. One fixed program checks independent instruction/data sinks ([shape](p2a-vexriscv-dual-protocol-checkpoint-2026-12-14.md), [P2 decision](p2-frozen-finite-profile-closure-2026-12-14.md)). |
| 3 | AHB-Lite SV Single, exact `ahb32-nonseq-single-okay-v1`, `ahb_single_opt_in=true` | Generated `ahb_to_wishbone` uses [SV adapter](../internal/ahblite_to_wishbone.sv) with hold, valid-HTRANS and selected SINGLE-only runtime guard enabled. The current [public guard](p4a-ahb-selected-single-runtime-guard-2026-12-14.md) rejects one sampled nonzero `HBURST` schedule. |
| 4 | Same exact AHB-Lite Single profile in VHDL | Generated [VHDL adapter](../internal/ahblite_to_wishbone.vhd) with the same three selected generics and bounded guard behavior. The [P2-C current-source repeat](p4a-ahb-selected-single-runtime-guard-2026-12-14.md) revalidated two public promotions per language. |
| 5 | AXI4-Lite SV Single, exact `lite32-serial-okay-cancel-v1`, `decoupled_write_opt_in=true` | Generated [SV AXI4-Lite adapter](../internal/axi4lite_to_wishbone.sv) with the decoupled-write option. One named public write/read staged verdict and a separate named cooperative reset schedule exist ([public repeat](p2c-axi4lite-single-public-promotion-2026-12-14.md), [reset](p1a-axi4lite-profiled-single-reset-2026-12-13.md)). |
| 6 | Same exact AXI4-Lite Single profile in VHDL | Generated [VHDL AXI4-Lite adapter](../internal/axi4lite_to_wishbone.vhd) with the same option. The named public staged verdict checks delayed write/read and held responses ([repeat](p2c-axi4lite-single-public-promotion-2026-12-14.md)); direct adapter and earlier public fixtures have other finite schedules ([inventory](p4a-selected-axi4lite-support-matrix-2026-12-12.md)). |
| 7 | Simple AXI4 SV Single, exact `simple32-id4-onebeat-okay-v1`, `accepted_handshake_opt_in=true` | Generated [SV simple adapter](../internal/axi4_to_wishbone.sv) with accepted-handshake option. This is 32-bit, four-bit ID, one-beat success response, **not full AXI4**. Public staged write/read and selected one-hot mask schedules exist ([public repeat](p2c-simple-axi4-single-public-promotion-2026-12-14.md), [mask](p4a-simple-sv-single-masks-checkpoint-2026-12-13.md)). |
| 8 | Same exact simple AXI4 Single profile in VHDL | Generated [VHDL simple adapter](../internal/axi4_to_wishbone.vhd) with the same option. Public staged write/read and a selected one-hot mask sequence exist ([public repeat](p2c-simple-axi4-single-public-promotion-2026-12-14.md), [mask](p4a-simple-vhdl-single-mask-sequence-checkpoint-2026-12-13.md)). |

The adapter associations above come from [`core/make_wrapper.py`](../core/make_wrapper.py)
and [`core/bus_defines.py`](../core/bus_defines.py); the named public
preflights are in [`main.py`](../main.py). A P2 validated promotion proves
selected observation, binding, candidate integrity and its **fixed**
executable verdict. It is not a declaration that every P4 behavior of that
bus is supported.

## Existing P4 evidence against the three clauses

The following are **observed slices**, not supported ranges. “Missing”
means neither the P2 certificate nor the cited finite P4 fixtures prove the
full corresponding behavior for a declared supported row.

| Route(s) | Width/topology, stall and masks already observed | Errors, reset, phase/order evidence; exact remaining gap |
| --- | --- | --- |
| 1 Pico | 32-bit Single direct binding; one delayed generated response and separate classic synthetic T3 monitors. No complete SEL/alignment or consecutive traffic range is established by the P2 smoke. | No broad reset-under-request, error, alternate response timing or complete independent protocol oracle for this **real selected wrapper**. The synthetic classic monitor cannot substitute for every real Pico timing schedule ([P2 decision](p2-frozen-finite-profile-closure-2026-12-14.md), [P4 gate](p4a-frozen-gate-decision-2026-12-13.md)). |
| 2 Vex | 32-bit data, two word-addressed CTI/BTE roles and independent error-free sinks; the fixed validator observes eight instruction responses, one store/load and delayed data. | CTI/BTE burst progression, SEL variants, stall/reset phases and ERR behavior are not qualified over a declared range. The one program establishes one order, not a general Dual protocol contract ([shape](p2a-vexriscv-dual-protocol-checkpoint-2026-12-14.md), [public promotion](p2c-vex-validated-public-promotion-2026-12-14.md)). |
| 3–4 AHB SV/VHDL | 32-bit Single; selected NONSEQ SINGLE independent delayed read, direct read/write and read–write–read schedules, and held WB request checks. The new generated guard gives one nonzero-burst rejection and distinct SINGLE recovery per HDL. | Public partial byte/halfword strobe and HWDATA phase range, varied `HREADY`/WB stalls, reset at each phase, repeated/consecutive SINGLE and SEQ/BUSY runtime exclusion remain incomplete. Adapter has no WB error input; ordinary supported profile is OKAY only. The guard's one error timing is explicitly bounded, not a general AHB error claim ([finite profile](p1a-ahb-finite-public-profile-2026-12-13.md), [guard](p4a-ahb-selected-single-runtime-guard-2026-12-14.md)). |
| 5–6 AXI4-Lite SV/VHDL | 32-bit Single, serial success profile; public staged AW/W write then AR read with independent delayed ACK and held B/R. Selected SV reset cancels one pending write; historical direct probes include other arrival orders and masks, and some public true-only fixtures cover additional slices. | A complete public **named-profile** mask/alignment, reset/late-ACK and channel arrival/fairness range is absent, especially VHDL selected reset. The profile rejects authored error/overlap/wider-width claims; direct error and 64-bit probes do not extend this named row. No full phase/order and unsupported-variant proof across all accepted arrivals ([selected inventory](p4a-selected-axi4lite-support-matrix-2026-12-12.md), [named reset](p1a-axi4lite-profiled-single-reset-2026-12-13.md)). |
| 7–8 simple AXI4 SV/VHDL | 32-bit, ID4, Single, one-beat OKAY; generated delayed AW/W write then AR read, held B/R, and selected one-hot `0001`/`1000` mask sequences. Separate Dual fixtures cannot qualify these Single rows. | Other mask/alignment and accepted arrival sequences, reset at each phase, repeated requests/fairness and unsupported live behavior remain incomplete. Burst/LAST and error channels are absent from the adapter; authored capability and extra source ports are rejected for the selected route, but that does not prove all runtime traffic cases ([profile](p4a-public-simple-axi4-capability-profile-2026-12-13.md), [gate review](p4a-frozen-gate-decision-2026-12-13.md)). |

Clause 1 cannot be judged complete until each row's actual declared
width/topology/stall/mask/reset/error range is approved and checked. Clause
2 still has the listed independent phase/order gaps; fixed P2 execution
cannot fill them. Clause 3 has selected preflight exclusions for authored
AHB bursts, AXI burst/LAST/error/width requests and malformed selected
ports, plus the bounded AHB runtime guard. It does **not** establish
fail-closed behavior for every partial feature or every callable
compatibility route. No one concrete RTL defect is isolated from this
inventory that can close an entire declared row within one bounded job, so
this slice changes no adapter or test.

## Explicit scope choice needed before a P4-A closure attempt

The implementation plan mentions default legacy routes, AXI Dual, AHB
bursts and custom features. The P2 finite certificate deliberately does
not include those compatibility commands. The following alternatives
state exactly which callable route classes would count as P4-supported;
they change no current command behavior.

| Scope alternative | Included in a future P4-A claim | Callable routes excluded from that claim | Minimum remaining consequence |
| --- | --- | --- | --- |
| **A — align with the eight P2 certified profiles (smallest coherent scope)** | Exactly rows 1–8 above: Pico SV direct Single; Vex SV direct Dual; named AHB, AXI4-Lite and simple AXI4 Single in each SV/VHDL language. | Named AXI4-Lite and simple AXI4 **Dual** SV/VHDL (four callable routes); legacy AHB Dual; unprofiled AXI4-Lite true; omitted/false AHB/AXI4-Lite/simple-AXI4 adapter options in Single or Dual; other unselected Wishbone; F03x/T02x Custom, NEORV32 native, Ibex/CV32E40S overlay, model/default generation and arbitrary external cores. | Publish these as compatibility/unsupported for the P4 claim and complete only the eight rows' stated protocol range. Decide whether “fail explicitly” applies when a caller asks a compatibility route to be *certified* rather than to every legacy execution. Current preflights do not make all excluded commands fail. |
| **B — also support named AXI Dual adapters** | A plus the four callable named AXI4-Lite and simple AXI4 Dual SV/VHDL routes. | All other classes excluded by A stay excluded, including AHB Dual and all omitted/false/default/custom routes. | Decide how synthetic Dual roles can count without a P2-certified real instruction origin, or complete the missing P2 source-role evidence first. Then qualify CORE/DATA independent sink, order, reset, mask and arbitration ranges for all four Dual routes; existing finite Dual fixtures do not suffice ([P2 role decision](p2-frozen-finite-profile-closure-2026-12-14.md), [AXI4-Lite inventory](p4a-selected-axi4lite-support-matrix-2026-12-12.md)). |
| **C — count every currently callable generation path** | A and B plus legacy/default/unprofiled AHB, AXI4-Lite, simple AXI4 and Wishbone generation, AHB Dual compatibility, custom F03x/T02x, native NEORV32, overlays, model-generated and other arbitrary paths. | None of those callable classes. | This is not a finite declared support set: several have known negative/default behavior or no adapter/profile contract. It requires new declarations, fail-closed selection or implementation changes, independent protocol runs and role/source decisions before P4-A could close. |

**Recommended scope decision:** adopt A as the provisional P4 support
denominator, because it matches the only eight routes with current P2
observation, checked binding and validated public promotion. Make the
compatibility versus unsupported-rejection meaning explicit before claiming
clause 3; otherwise A cannot close by wording alone. If callable named Dual
routes must be P4-supported despite their P2 disposition, choose B and
resolve their source roles. If defaults/custom must count, choose C and keep
P4-A open for the wider engineering program.

No HDL was run for this source/evidence review. The frozen P4-A status is
**In progress**; no ledger, checklist, public behavior or gate denominator
changed.

## Later simple AXI4 Single stateful transaction

The [current-source requalification](p2c-simple-axi4-single-stateful-requalification-2026-12-14.md)
adds one masked write and same-address readback per SV/VHDL Single route with
independent byte-backed response and held-response oracles. The selected
profile remains `simple32-id4-onebeat-okay-v1`. This strengthens the finite
mask/stall and response-order evidence for rows 7–8 above. Other mask and
arrival sequences, reset phases, repeated requests and unsupported live
traffic remain outside these jobs; P4-A remains open.
