# Revised frozen P1-C clause review after subword loads

This review applies the unchanged Phase 1 §1C, T01–T09 and frozen P1-C row.
It incorporates evidence accepted after the earlier
`p1c-frozen-closure-audit-2026-12-13.md`. **Recommendation: P1-C remains
Open.** The named private ACT and directed NEORV32 receipts are meaningful
execution checks, but the applicable 32-bit workload set does not yet run
through one reusable public exact-event and final-state qualification gate.
This review adds no criterion or gate ID.

| Case | Accepted selected evidence | Remaining boundary |
| --- | --- | --- |
| T01 reset | The source-pinned reset-epoch replay checks external accepted/ACK pairs, zero reset-clock DATA transfers, restarted RVFI, mtvec mode 1, dependent register/RAM differences and terminal state. The old cold-equality objection is resolved for this CV32E40S fixture. | Other declared cores and hidden/internal responses are not inferred from the selected external receipt. |
| T02 fetch | Configured-base-zero image, CORE ACK and retirement replay pass. | The selected wrapper hardwires boot address zero; alternate base stays explicitly unsupported until a real binding and relocated image exist. |
| T03 stores | Mapped I-sw executes real distinct stores with DATA/RVFI write reconciliation, selected Sail-byte comparison, responses, tohost and final RAM replay, also under fixed and seeded waits. | The exact expected address, data and order for **every** accepted store have not been independently enumerated from the package before the run. Sail words were preloaded, so whole-signature equality cannot establish execution. Add a source-derived write plan or independent execution trace, compare it to accepted events and RVFI, then route the named case through the public per-case gate. |
| T04 loads | I-lw plus LB/LBU/LH/LHU mapped ACT receipts match accepted DATA response to RVFI load, byte lane, sign/zero result and final state. The first LB comparator failure and its corrected saved replay remain separately recorded. | These are private selected runs; a public per-case gate and other declared profiles remain. |
| T05 masks | I-sb and I-sh saved runs reconcile 170/166 DATA/RVFI stores. Selected signature write bytes match independent Sail bytes, and initial-image replay proves omitted final bytes; focused mutation controls reject changed selected or preserved bytes. | A package-derived expected address/byte/order plan for every store, and applicable supported topology/width qualification, remain. No cross-word halfword claim follows from the saved SH masks. |
| T06 control | BEQ/JAL/JALR mapped runs complete. The private RVFI PC oracle derives BEQ and JAL targets from instruction encoding; the JALR case checks 125 recorded rs1-derived targets. | The run's observed instruction stream still supplies the comparison inputs. An independently expected ordered per-package flow and terminal result is needed to reject a valid but wrong path that self-consistently retires. The BEQ target equal to fallthrough is observationally ambiguous and must stay excluded from a taken/not-taken claim. Route the named cases through the public gate. |
| T07 fixed waits | One private I-sw fixture passes 1/2/5-cycle accepted-response, RVFI, tohost and final-state replay after the source-pinned OBI parity/rearm/drain corrections. | Representative load/control workloads and public selected profiles remain; the earlier negative receipts stay negative. |
| T08 seeded waits | Repeated seed yields identical raw bytes and waits; changed seed changes waits while preserving retired instructions, normalized DATA responses, final GPR/RAM and printer for I-sw. | This proves selected I-sw deterministic variation, not a broad workload/topology matrix. |
| T09 split backing | The real NEORV32 directed split-image case reads DATA word 5, writes 5 and completes. A saved paired image-only mutation to 6 changes DATA response and completion while the exact CORE fetch remains unchanged. The earlier independent-traffic objection is resolved for this selected fixture. | Arbitrary Dual topology or internal physical storage is not inferred from role ports. |

The two mapped high-region CV32E40S wrapper mutants remain distinct completed
wrong-state examples against the same source-pinned reference: one first
changes a read halfword and retires tohost 3; the other first changes an upper
write byte and retires tohost 1 with wrong terminal x14/x15. They support
the frozen two-broken-wrapper clause without reclassifying the historical
noncompletion A/B runs.

## Shortest truthful closure path

1. Pin independent package-derived T03/T05 expected address, mask, data and
   order plans, and a T06 ordered PC/result plan. Compare each against the
   accepted edge and RVFI stream, retaining first mismatches. Use actual
   selected writes and register effects because the ACT ELF preloads Sail
   signature words.
2. Feed the accepted T01–T09 case oracles through the existing public per-case
   validator with explicit supported/unsupported profile selection, exact
   responses, completion and final-state records. Reuse the accepted T01
   reset and T09 image-mutation controls; do not rerun HDL solely to replace
   their saved evidence.
3. Review the two completed mapped mutants and the public report against the
   unchanged P1-C clauses. Close only for declared selected profiles once
   every applicable case has a response-aware, execution-sensitive result.

The accompanying `test_p1c_t05_saved_masks.py` is one source-only increment
toward item 1: it checks selected and preserved bytes on pinned receipts and
rejects two mutations. It does not yet supply an independent full event plan.
