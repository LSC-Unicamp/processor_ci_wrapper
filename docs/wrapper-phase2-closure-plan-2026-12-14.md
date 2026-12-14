# Wrapper Phase 2 closure plan from the accepted December 14 tip

The [later finite-profile closure decision](p2-frozen-finite-profile-closure-2026-12-14.md)
supersedes the open-gate status and next-step statements below. This plan
remains the historical implementation order and gap record.

This plan applies the unchanged P2-A, P2-B and P2-C clauses in
[the fixed ledger](active-phase0-1-2-4-freeze-ledger.md) to Wrapper
`7990f08`. It updates the earlier
[phase closure plan](wrapper-phase-closure-implementation-plan-2026-12-13.md)
with accepted work. The frozen checklist, its gate IDs and denominator do not
change. A passed signature smoke or adapter-only fixture does not prove that
the generated wrapper connects a real processor correctly.

## Current scope and gaps

| Gate | Accepted evidence | Gap that prevents a broader Phase 2 claim |
| --- | --- | --- |
| P2-A: observed interface | Selected SV and VHDL paths have typed tool observations, resolved selected parameters or generics, clock/reset, and separate fail-closed protocol identification. Pinned Aquila native and VexRiscv Wishbone Dual original tops are clause-complete **observation-only** profiles. | Named AXI4-Lite and simple AXI4 Dual public profiles prove distinct primary and data endpoints, but the primary request's architectural origin is unproved. Their synthetic fixtures issue reads and writes without identifying fetches. `core/axi4lite_dual_selected_observation.py` and `core/simple_axi4_dual_selected_observation.py` therefore retain primary as `other`, an empty instruction group and unknown physical storage. No current RV-Bench config directly selects a named AXI Dual CPU. Aquila/Vex original-top roles cannot be assigned to those generated AXI ports without a proved bridge and source associations. |
| P2-B: checked plans and adapters | The exact declared PicoRV32 direct, F03x/T02x/NEORV32 VHDL, AHB Single, and named AXI4-Lite/simple AXI4 Single/Dual SV/VHDL profiles meet the three frozen binding clauses. Their selected endpoint, typed-operation and post-render adapter receipts have focused evidence. `--require-selected-p2b-binding` rejects an unqualified selection before staging. | An unprofiled `decoupled_write_opt_in=true` AXI4-Lite public selection remains accepted for compatibility and bypasses the named source and rendered-binding receipts. Other omitted/false and model-generated paths retain compatibility expressions. They have no global typed-binding guarantee. An exact strict closure invocation must demonstrate which commands are certified. Certifying every public route would require qualifying these routes or an explicit compatibility migration. |
| P2-C: isolated reproducible generation | Closed for the declared staged, include-free, one-file typed SV Wishbone Single profile. Its synthetic known-good repeat, candidate digest, failure preservation and source/config checks meet the unchanged clauses. | Broader legacy routes lack proven consumed-header closure, complete generated-source identity, a validator-read-to-replacement seal, mandatory expected digest and representative known-good repeats. `main.py` rechecks selected sources and the generated validation unit, but unlisted headers and remaining same-user time-of-check gaps can escape those finite snapshots. These become closure requirements for any **newly declared supported** route; they do not reopen the already accepted one-file profile. A real PicoRV32 repeat would strengthen the present evidence without broadening its claim. |

P4-A bus timing, masks, errors, reset and burst behavior is a separate gate.
Phase 2 must not borrow its passing adapter-only tests as evidence for CPU
port roles or generated bindings. Parent M2 also depends on its declared P4
contracts.

## Implementation order

1. **Record a strict supported-profile boundary.** Keep existing commands and
   default compatibility behavior. Use the existing
   `--require-selected-p2b-binding` for named binding certification and record
   one exact public invocation with source, tool and generated-candidate
   digests. Show one unprofiled AXI4-Lite compatibility request rejects
   before staging under that flag. This is P2-B evidence, not a new validator.
   A global P2-B claim remains open while unprofiled public routes are
   selectable without that flag.
2. **Choose and pin a real Dual CPU route.** The existing 202-core survey
   found no direct AXI Dual source. VexRiscv has separate source-traced
   instruction/data Wishbone masters with 30-bit word addresses, 32-bit
   data, CTI/BTE/ERR. Aquila's native cache-line path is 256 bits and needs
   line assembly plus device and atomic policy. Start with a VexRiscv
   **direct Wishbone Dual** contract: the existing AXI-to-Wishbone adapter
   already outputs Wishbone and is not an input bridge for VexRiscv. Specify
   word-to-byte conversion, linear burst beat handling, error propagation,
   reset, backpressure and explicitly unsupported traffic. This direct route
   advances a real native Dual profile; it does not establish named AXI Dual
   primary roles.
3. **Implement the finite VexRiscv direct Dual binding in isolated slices.** Keep the
   original-top observation and protocol classifier as upstream pins. First
   add a typed connection plan and exact instruction/data source-to-wrapper
   associations. Then implement each transport direction with independent
   sink tests for address/byte-enable conversion, delayed responses, CTI/BTE
   and ERR. The binding must fail closed on features it cannot preserve.
   The existing SV template exposes neither per-sink quiescence attestation
   nor a Vex error contract; its non-SIMULATION Controller exposes ACK/data
   only. First render a default-off **SIMULATION-only** selected route with
   two explicit quiescence inputs and an explicitly selected error-free sink
   policy. Reject non-SIMULATION and PIPELINED_WISHBONE until the Controller
   and sink reset/error behavior are proved separately.
   Compile and run the *generated* wrapper with a source-pinned processor and
   independent memory responses. An architectural fetch and a data load/store
   must reach the intended external ports. If this binding cannot meet the
   required burst/error contract, leave the profile unsupported and select a
   different real CPU; do not relabel the synthetic primary bus as instruction.
4. **Resolve the separately supported named AXI Dual role gap.** A direct
   VexRiscv Wishbone binding cannot qualify the named AXI4-Lite or simple
   AXI4 Dual primary bus. The unselected local
   `VexRiscvAxi4WithIntegratedJtag.scala` generator (SHA-256
   `1fc755f3bbb65d810f2c43186e3a22bf105012b9e8737a2741a8ef5f0bfdacc4`)
   declares separate instruction/data AXI masters. The private
   [generated-top observation](p2a-vex-axi-dual-generator-observation-2026-12-14.md)
   (`e64519e`) found 68 ports with burst/LAST and one-bit IDs; it matches
   neither the named 40-port AXI4-Lite nor 44-port simple AXI4 Dual
   signature. A finite full-AXI profile or bridge would need its own
   semantics and accepted request evidence. Keep the named Dual gap open
   until a source-pinned real CPU variant actually matches, or explicitly revise the
   declared certified support set while preserving old commands as
   compatibility. The second route is a support-scope decision, not an
   inference from adapter fixtures. For an AXI Dual variant, bind the
   real instruction and data request origins to the full observed primary and
   `DATA_` or `DATA_AXI_` port groups. Add a fail-closed role receipt before
   rendering in the named Dual admission, compare an authored `two_memory`
   value with the proved roles, and retain `physical_storage=unknown`. A mixed
   primary bus needs an attributed accepted trace of both fetch and data
   traffic and an explicit `mixed` role. Preserve current `other`/empty
   instruction results for profiles without that proof. Recheck both SV and
   VHDL selected variants that are declared supported.
5. **Extend P2-C to each newly supported route.** Snapshot the exact prepared
   and consumed sources, generated validation unit, selected config and
   candidate bytes; reject unprovable include closure. Keep private patches
   through validation, seal the validated candidate, and compare the final
   digest before atomic promotion. Run two identical pinned positive jobs and
   one known-good-preserving failure for the new Vex profile. Use a bounded
   real PicoRV32 staged repeat first to exercise the existing one-file route.
6. **Make the milestone decision from accepted evidence.** For each declared
   supported profile, map all three unchanged clauses of P2-A/B/C to a
   current source and tool receipt, a generated-binding receipt, and a
   reproducible candidate-promotion receipt. Record unsupported and
   compatibility selections separately. Close Phase 2 only when every
   declared supported route has this evidence and no unreviewed default
   fallback is counted as support. Keep P4-A/B and parent M2 open until their
   own unchanged acceptance clauses are met.

## Verification budget and parallel work

Source-only contracts and documentation need diff review and syntax checks;
add a focused pure test only for a meaningful fail-closed decision. Public
selection and promotion changes need a few directly implicated tests. Bridge
and generated-wrapper behavior need focused independent-sink simulation with
source and tool pins. Run heavy Wrapper jobs serially in separate build roots
with `-j1` where applicable, at least 12 GiB `MemAvailable` and 4 GiB free
`/tmp`, a bounded timeout, and RSS/scratch records. Independent source-only
P2-A contract, P2-B strict receipt and P2-C one-file repeat preparation can
proceed in parallel; integrate reviewed commits serially. Do not add gate
rows or make a broad suite automatic for each small change.

## Progress and next closure boundary

The strict named public receipt (`e810146`) and two real PicoRV32 staged
repeat jobs (`5c61118`) complete the first finite checks in this order. The
Vex direct path now has a pinned 27-port plan (`c961b59`), a deterministic
two-endpoint renderer (`d32a06f`), a default-off public simulation selection
(`7bfc1d5`) and strict selected-binding admission (`944a6f6`). Two public
promotions reproduced identical candidate bytes and rejected injected drift
without replacing known-good output (`3a44354`). The exact generated wrapper
completed its first instruction cache line (`0e9afa3`). A real public-route
store/load exposed a continuous-CYC classic rearm defect (`847f9c5`); the
bounded endpoint correction (`26083db`) and one public requalification
(`0ef1325`) then passed a distinct-address-space store of 42, load of 42,
writeback and subsequent retirement. Historical failed runs remain in their
own checkpoints.

These results do not settle the remaining Phase 2 gates. The Vex public
route currently promotes its deterministic candidate without a response-aware
validation verdict in that same promotion; two separately validated public
jobs and failure-preserving runtime validation are still needed before
extending P2-C certification to Vex. The endpoint's identical back-to-back
classic commands without a visible gap, error-bearing sinks and non-simulation
Controller path remain outside the selected capability. Most importantly,
the named AXI4-Lite/simple AXI4 Dual primary ports still lack source-attributed
fetch/data/mixed origins, so the Vex Wishbone result cannot close global
P2-A. Resolve that with a matching real AXI CPU/bridge and exact source
association, or explicitly classify the named Dual routes as compatibility
outside the certified support set while preserving their commands. Make that
support-scope decision before any parent Phase 2 closure claim.
