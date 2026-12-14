# Phase 2 finite-profile closure decision — 2026-12-14

The later [full declared-route review](p2-current-tip-route-closure-2026-12-14.md)
closes P2-A, P2-B and parent Phase 2 for the eight exact certified public
profiles. The open-parent wording below is this decision's historical state.

The later [Single-profile P2-C decision](p2c-three-single-public-closure-2026-12-14.md)
closes the AHB-Lite, AXI4-Lite and simple AXI4 Single P2-C gaps listed
below for their six exact SV/VHDL fixtures. The table remains the historical
gap record at this decision point; parent Phase 2 still requires a full
declared-support review.

**Decision: P2-A, P2-B and P2-C have a complete certified intersection for the
two declared public profiles below. Parent Wrapper Phase 2 remains open.**
This is a finite support decision against
the unchanged three acceptance clauses of each gate in the
[fixed ledger](active-phase0-1-2-4-freeze-ledger.md). The
[frozen checklist](project-progress-checklist.md), gate IDs and denominator
are unchanged. Parent M2 and Phase 4 retain their separate open contracts.
AHB and AXI Single selections with accepted P2-A/P2-B evidence still need
P2-C validated public promotion before parent Phase 2 can close.

| Certified public profile | Exact boundary |
| --- | --- |
| PicoRV32 Wishbone Single | Pinned `picorv32_wb` SV source and original config, explicit 25 parameter overrides and three resolved source-local parameters, one file without includes, ten checked direct Wishbone edges and explicit endpoint actions, `typed_sv_direct_validate=True`. The validator establishes signature smoke, while separate bounded generated-wrapper execution checks a delayed bus response. |
| VexRiscv Wishbone Dual | Pinned original 27-port SV top and config, separate source-traced iBus instruction and dBus data roles, exact 27 CPU plus two 23-edge endpoint associations, `SIMULATION`, `error-free-sink-v1`, two named external sink-quiescence inputs, `--require-selected-p2b-binding` and `--vexriscv-dual-validate`. The fixed staged validator establishes eight instruction responses, one delayed store and load, CPU readback/writeback of 42 and following execution. It is limited to the pinned program and error-free independent sinks. |

## Frozen-clause decision

| Gate | Accepted evidence for the declared profiles | Decision and limit |
| --- | --- | --- |
| P2-A — observed interface | Pico's public route checks fresh Verilator top ports and all 25 authored plus three source-local resolved parameter values against the pinned source. Vex's [original-top observation](p2a-vexriscv-finite-observation-decision-2026-12-14.md) records 27 resolved ports, clock/reset, no overridable top parameters, an independently classified Wishbone-with-CTI/BTE/ERR protocol, and source-distinct instruction/data origins. Both admissions use explicit roles and record physical storage as unknown. | **Met for these two exact SV tops.** Neither Dual role count nor `two_memory` proves two RAMs. VHDL observations and other SV variants retain their own bounded receipts and are outside this end-to-end certified intersection. |
| P2-B — typed plans and adapters | Pico's checked direct plan, source-grounded parameter/endpoint policy, generated associations and lint reject missing or changed bindings before promotion. Vex's [source-pinned direct plan](p2b-vexriscv-dual-direct-plan-checkpoint-2026-12-14.md), [renderer](p2b-vexriscv-dual-selected-renderer-checkpoint-2026-12-14.md) and [strict public receipt](p2b-vexriscv-strict-selected-binding-2026-12-14.md) check all CPU and endpoint associations and explicit defaults. Word-to-byte conversion and separate instruction/data request paths are exercised in the generated wrapper. | **Met for these exact generated bindings.** Adapter state and wider electrical/protocol behavior belong to P4; the strict binding flag alone is not a Phase 2 certificate. The earlier [broader finite P2-B decision](p2b-current-tip-finite-closure-decision-2026-12-14.md) remains a mapping-only result for its named fixtures. |
| P2-C — isolated reproducible generation | The [Pico selected-profile closure](p2c-selected-profile-closure-2026-12-13.md) checks the one-file no-include source/config/plan/candidate digests, private staged validation, two identical positive promotions and known-good preservation on failure; [real Pico repeat](p2c-pico-staged-repeat-2026-12-14.md) adds two serial current-tip public jobs. The [Vex validated promotion](p2c-vex-validated-public-promotion-2026-12-14.md) ran two serial independent build roots with identical candidate SHA-256 `af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22` and identical response-aware verdict; a rejected verdict preserved known-good bytes. Pinned selected inputs and candidate bytes are rechecked before promotion. | **Met for these exact staged selections.** Vex uses an already generated pinned one-file RTL input, not a general Scala discovery process. Unlisted includes, arbitrary source closure and concurrent same-user replacement races are outside these finite profiles. |

## Named AXI Dual support decision

The [202-config survey](p2a-dual-real-core-candidate-survey-2026-12-14.md)
found no selected real CPU whose top directly matches the named 40-port
AXI4-Lite Dual or 44-port simple AXI4 Dual signatures. Their synthetic
fixtures establish two distinct endpoints, but identify the primary bus as
`other`, leave `instruction` empty and leave physical storage unknown. The
[role-scope API](p2a-named-axi-dual-role-scope-2026-12-14.md) returns
`p2a_role_certified=False` and `role_unproved`. Vex's Wishbone ports and
Aquila's native ports cannot supply that missing AXI source association.

**Both named AXI Dual variants are unsupported for Phase 2 certification.**
Their current generation commands remain callable for compatibility and
retain the existing bounded mapping/adapter receipts. Neither those commands
nor `--require-selected-p2b-binding` assert an instruction-only primary
origin or Phase 2 certification. Unprofiled AXI4-Lite and legacy/model
generation remain compatibility paths; omitted validation cannot earn a
P2-C claim.

| Remaining public family | Accepted Phase 2 evidence | Parent closure gap |
| --- | --- | --- |
| AHB-Lite Single, SV/VHDL | Exact selected-top observation and checked generated Processor/adapter binding. | No matching two-job staged public validation and known-good failure preservation for the selected generated wrapper. Selected adapter timing is separately bounded under P4. |
| AHB-Lite Dual | No admitted selected Dual capability profile. | Unsupported until a real or declared synthetic top, source roles and generated binding are specified. |
| AXI4-Lite Single, SV/VHDL | Exact named selected-top observation and complete typed rendered Processor/adapter receipts. | No corresponding P2-C validated public repeat. The unprofiled opt-in route cannot borrow the named receipts. |
| Simple AXI4 Single, SV/VHDL | Exact named selected-top observation and complete typed rendered Processor/adapter receipts. | No corresponding P2-C validated public repeat. This selected adapter subset omits full AXI4 burst/LAST semantics. |
| Named AXI4-Lite and simple AXI4 Dual, SV/VHDL | Exact synthetic 40/44-port observation and complete P2-B rendered mapping receipts. | Unsupported for certification by the explicit source-role decision above; no matching real selected CPU or P2-C repeat. |

The Single selections are **open candidates**, not demoted compatibility
routes. Their accepted P2-A/P2-B evidence remains valid. The smallest next
closure work is a bounded staged validation and reproducibility/failure
preservation pair for each declared supported Single family, in both
languages if both are retained in the certified support set. Stateful
protocol qualification remains under P4.

The public Vex CLI with all options in the table produced the same candidate
SHA-256 as the two validated API jobs in a separate output root. That hash
checks command routing; the two saved API jobs provide the validation
verdicts. No new simulator run is attributed to this decision review. Existing
failed and diagnostic runs remain recorded in their separate checkpoints.
