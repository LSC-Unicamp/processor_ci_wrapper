# Phase 2 declared-route closure review — 2026-12-14

**Decision:** P2-A, P2-B, P2-C and parent Wrapper Phase 2 are closed for the
eight exact selected public profiles below. This applies the existing three
clauses of each gate in the [fixed ledger](active-phase0-1-2-4-freeze-ledger.md)
to a finite declared support set. It does not certify arbitrary cores, default
model generation, or every callable compatibility route. The frozen checklist,
gate IDs, denominator and acceptance clauses are unchanged. M2 and P4 retain
their separate open contracts.

| Certified public selection | P2-A observation and P2-B binding | P2-C validated public promotion |
| --- | --- | --- |
| PicoRV32 SV Wishbone Single | [Pinned top and resolved parameter evidence](p2-frozen-finite-profile-closure-2026-12-14.md) and checked direct endpoint plan. The source is one selected file with no consumed includes. | [Two staged public jobs](p2c-pico-staged-repeat-2026-12-14.md), candidate and input digests, smoke verdict and failure preservation. A current-tip rerun passed with two identical candidate digests `ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7`. This verdict is signature smoke; the separate generated-wrapper delayed-response check has its own bounded receipt. |
| VexRiscv SV Wishbone Dual, SIMULATION | [Original-top source roles](p2a-vexriscv-finite-observation-decision-2026-12-14.md), checked 27-port CPU/two-endpoint plan and [strict selected binding](p2b-vexriscv-strict-selected-binding-2026-12-14.md). Requires the pinned generated source, explicit error-free independent sinks and named quiescence inputs. | [Current split-image two-promotion requalification](p4b-vex-selected-split-image-requalification-2026-12-14.md) keeps the source/candidate identity and requalifies the changed fixed program and endpoint. The [earlier public repeat](p2c-vex-validated-public-promotion-2026-12-14.md) is historical for its prior program. |
| AHB-Lite Single, SV and VHDL | [Selected top/role observation](p2a-public-ahb-selected-observation-checkpoint-2026-12-14.md), [SV/VHDL generated binding](p2b-ahb-single-selected-binding-2026-12-14.md), exact `ahb32-nonseq-single-okay-v1` capability. | [Current masked write/readback public repeat](p4a-ahb-selected-one-store-public-requalification-2026-12-14.md) ran two promotions per language and selected-source mutation preservation. The [earlier read-only repeat](p2c-ahb-single-public-promotion-2026-12-14.md) is historical for its source/bench bytes. |
| AXI4-Lite Single, SV and VHDL | [Fresh 21-port observation](p2a-axi4lite-selected-single-observation-2026-12-14.md), checked CPU/adapter receipts, exact `lite32-serial-okay-cancel-v1` capability and true opt-in. | [Current stateful two-promotion requalification](p4b-axi4lite-single-selected-backed-readback-2026-12-14.md) covers same-address masked readback and the corrected VHDL bench. The [earlier distinct-address repeat](p2c-axi4lite-single-public-promotion-2026-12-14.md) is historical for its source/bench bytes. |
| Simple AXI4 Single, SV and VHDL | [Current-source requalification](p2c-simple-axi4-single-stateful-requalification-2026-12-14.md) preserves the selected 23-port observation and checked CPU/adapter bindings, exact `simple32-id4-onebeat-okay-v1` capability and true opt-in. The capability is a one-beat subset. | [Two new public staged jobs per language](p2c-simple-axi4-single-stateful-requalification-2026-12-14.md) with masked same-address readback through explicit byte backing, independent delayed response verdict and selected-source mutation preservation. The [earlier repeat](p2c-simple-axi4-single-public-promotion-2026-12-14.md) covers the prior distinct-address source. |

The [six Single-profile decision](p2c-three-single-public-closure-2026-12-14.md)
records each language's candidate SHA-256 and the unchanged P2-C clause
mapping. The [earlier Pico/Vex decision](p2-frozen-finite-profile-closure-2026-12-14.md)
records their exact parameter, role, endpoint and promotion boundaries.
Those historical documents retain their earlier open-parent wording as a
record of the state before this full route review. The [eight-route
current-pin audit](p2-eight-route-current-pin-audit-2026-12-14.md) checks
today's selected source, sink and adapter bytes against the staged pins and
maps each current candidate to its qualifying public repeat.

## Remaining public routes

| Route | Current disposition |
| --- | --- |
| Named AXI4-Lite and simple AXI4 Dual, SV/VHDL | Unsupported for Phase 2 certification. The [202-config/source-role decision](p2-frozen-finite-profile-closure-2026-12-14.md) found no selected matching real CPU and no proved instruction origin for the primary AXI endpoint. Synthetic mapping/adapter receipts cannot supply that role. Existing commands remain callable for compatibility, without a P2 certificate. |
| AHB-Lite Dual | Unsupported: no admitted selected Dual source-role/capability profile or validated public promotion. |
| Full AXI4 with burst/LAST | Unsupported by the simple one-beat capability. Its adapter lacks the full descriptor/last-beat contract. |
| F03x and T02x Custom/Dual VHDL; NEORV32 native VHDL | Historical custom compatibility selections. Their exact source/typed-map and bounded execution receipts remain valid, including the selected F03x repeat, but there is no matching complete P2-C validated public repeat for all three. The [P0-B electrical classification](p0b-electrical-compatibility-decision-2026-12-13.md) already treats historical Custom/Dual VHDL inputs as compatibility, with unknown electrical properties. No general custom or native bridge is certified here. |
| Ibex/CV32E40S overlay, Aquila observation and other model or legacy generation | Existing compatibility or observation-only paths. Signature smoke, source observation or model output cannot substitute for an exact checked connection plan and validated repeat. |
| Unprofiled AXI4-Lite true; omitted/false AXI options | [Compatibility unqualified](p2b-public-compatibility-classification-2026-12-14.md). Named receipts run only for the selected capability; omitted/false preserve legacy bytes. Unprofiled simple AXI4 true is rejected before staging. |

The support boundary is selected by the existing exact profile options and
receipts: Pico's `typed_sv_direct_validate`, Vex's strict selected binding and
`vexriscv_dual_validate`, or the named Single capability with
`selected_adapter_validate`. A call that omits the qualifying selection may
still work as a compatibility command, but receives no Phase 2 certificate.
No default, legacy command, wrapper output or production source was changed
by this review. P4 protocol timing, reset, masks, electrical and memory
topology remain outside this Phase 2 decision. A wrapper can still be wrong
on a P4 behavior even when its selected P2 interface and promotion pass.

## Review check

The original review at Wrapper `eb61996` observed the resource-gated Pico public repeat passing `1/1`
focused pytest case, containing two serial staged jobs; the saved local
report recorded identical source, config, plan, candidate, verdict and
normalized tool commands. The current-tip Vex repeat passed `1/1` focused
case. The six Single public repeat receipts were already accepted and were
reviewed from their pinned records; that original source-only closure review did not
repeat those HDL builds. Later fixture replacements and current public repeats
are classified in the audit linked above.

## Selected AXI4-Lite source requalification

The selected AXI4-Lite Single SV/VHDL fixture sources were later
[requalified with same-address masked memory readback](p4b-axi4lite-single-selected-backed-readback-2026-12-14.md).
Their source and bench pins changed while the generated wrapper candidate
hashes and named capability stayed the same. Real selected observation,
binding and two validated public promotions per language passed for the
changed sources; the historical source pins in the earlier P2-C checkpoint
apply only to its original fixture bytes. This addendum preserves the eight
route types and the P2 closure decision's finite scope.

**Selected Vex Dual program replacement, 2026-12-14.** The [split-image requalification](p4b-vex-selected-split-image-requalification-2026-12-14.md) keeps the same Vex source, 27-port observed plan, public Dual SIMULATION route and generated candidate SHA while changing the fixed validation program and endpoint cache-rearm source. Two real validated public promotions reproduced the candidate and the exact same-address instruction/data split-image verdict; direct classic rearm and focused failure controls passed. Earlier two-data-beat program receipts remain historical for their bench/endpoint bytes. P2-A/B/C stay Closed for this exact requalified route; P4-A/B retain their separate gate limits.

**Selected simple AXI4 Single alignment correction, 2026-12-14.** The
[selected guard checkpoint](p4a-simple-axi4-single-alignment-guard-2026-12-14.md)
changes only the named SV/VHDL Single adapter selection and generated
candidate bytes. Its current public P2-C test again passed two validated
promotions and source-drift preservation per language at candidate SHA-256
`8637de6afdf17bbfc21f9e138caba6a4fa1a7ae52e5a578ad7312aff81fe2dcf`
(SV) and
`880cf38d090df06417b33be357a219e21dbac589a96ae2b8dd98afc054c2eb60`
(VHDL). The earlier simple AXI4 candidate hashes in this document and its
linked receipts remain historical. The certified route types are unchanged.
