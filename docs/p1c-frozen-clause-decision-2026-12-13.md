# P1-C frozen-clause decision — 2026-12-13

**Scope update:** The user clarified that ACT belongs to the later
ProcessorCI Tests integration. The ACT analysis below is retained as a
historical checkpoint, but its proposed ACT candidate matrix is not the
Phase 1 closure path. P1-C will be reassessed against small deterministic
Wrapper workloads with independent response and final-state checks, as
required by the unchanged §1C and M1 criteria.

**Decision: Open.** This review applies the original Phase 1 §1C and M1
wording, the frozen P1-C row in `active-phase0-1-2-4-freeze-ledger.md`, and
the accepted selected 32-bit receipts. It adds no criterion or checklist row.
The selected CV32E40S ACT jobs use a repaired wrapper, pinned source/image and
an explicit shared RAM plus exact-base printer map. The NEORV32 T09 job
declares split instruction/data images. Port count alone does not choose the
backing topology.

| Frozen workload | Accepted selected evidence | Reusable qualification boundary |
| --- | --- | --- |
| T01 reset/restart | Saved CV32E40S reset-epoch replay pairs external accepts/responses, observes zero writes through reset, and compares the reset-specific mtvec-dependent final state. | Pure saved replay; no new-candidate per-test route. |
| T02 fetch base | Saved ACT I-sw/BEQ/JAL image-to-CORE ACK/RVFI replay passes at the selected configured base zero. | Alternate base is unsupported by the hardwired boot address; pure saved replay only. |
| T03 SW/data dependency | Pinned I-sw ACT body matches 1,087 Sail PCs and 97 stores; accepted DATA/RVFI writes, response values, final RAM and tohost are checked. One opt-in live I-sw capture earns a public `directed` result. | Live mode selects this one exact source/job profile. |
| T04 loads | Saved LW and LB/LBU/LH/LHU receipts check accepted read lane/sign result, dependent writes and final state; four subword cases have public saved `directed` reports. | Saved hashes only for the subword cases; no general new-candidate route. |
| T05 byte masks | Saved SB/SH ACT bodies compare selected stores to independent Sail source/trace plans, byte lanes, responses and final touched RAM; the old SB comparator failure remains visible separately. | Public qualification accepts the exact saved receipts only. |
| T06 control flow | Saved BEQ/JAL/JALR bodies match independent source-bounded Sail PC sequences and package instructions, with response/final replay and tohost 1; wrong BEQ path fails at its first body retirement. | Public qualification accepts the exact saved receipts only. |
| T07 fixed waits | Fixed 1/2/5 private I-sw receipts pass exact per-port wait-sample replay, grants versus accepted responses, full Sail body and identical final architecture. | New structured helper qualifies the six pinned saved wait receipts; no new-candidate fixed-wait run. |
| T08 seeded waits | Repeated seed produces identical raw schedule/edges; alternate seed changes timing while retaining the same retired state, DATA effects and final RAM/GPR. | Same saved helper; no new-candidate seeded-wait run. |
| T09 split memory | Selected real NEORV32 VHDL split-image run has two directed DATA ACKs, a versioned per-test result and a DATA-image mutation with unchanged CORE fetch bytes. | A separate selected VHDL fixture/report, not the ACT public command. |

The two broken-wrapper requirement has independent accepted evidence. Against
one corrected-map reference and pinned ACT image, the high-region read-halfword
mutant first differs at DATA response 226 and RVFI order 215, then retires
tohost `3`. The upper write-byte mutant first differs at accepted edge 3967
and RVFI order 2526, then retires tohost `1` with wrong terminal low-32-bit
x14/x15 values verified against their last RVFI writes. Each exact mutant SHA
separately passed the old signature smoke. All DATA accepts pair with
responses; one final CORE fetch is outstanding at the finite post-tohost
cutoff and is never counted as complete. The explicit printer map removes the
earlier RAM alias. These are two distinct completed wrong architectural final
states, not the older A/B noncompletion diagnostics.

The signature remains `smoke_only` in the opt-in ACT qualifiers. This matters:
the ACT image preloads its Sail signature, so whole-region equality alone is
not execution proof. The source-bounded body, accepted responses, retired
stores, final RAM/GPR and terminal completion supply the meaningful positive
oracles. P1-A/B/D are closed for their declared supported profiles, but that
does not promote a P1-C saved receipt into a fresh directed result.

**Exact blockers:** First, M1 asks for a *reusable validator that runs at
least T01–T09* where applicable and reports per-test response/final-state failure.
Today `scripts/p1c_act_qualify_case.py` can capture one new I-sw job, while
other ACT workloads are exact-hash saved qualifications; T01/T02 are separate
pure replays, T07/T08 use a separate saved-manifest command, and T09 uses a
separate selected VHDL directed report. There is no shared selected job/plan
interface that executes a new candidate across applicable unified and split
cases and emits one structured per-case outcome with accepted/completed and
final-state evidence. Second, the original §1C workload wording also names
ADD/SUB/shifts/logical dependencies, repeated read-after-write accesses and
known final results. Current real ACT saved packages and the selected
synthetic ADD/branch fixtures do not jointly show an independently expected,
reusable selected-core result for all those operations. Their missing
applicability and expected outcomes must be made explicit in the same
qualification matrix; a signature or self-consistent observed trace is not
an independent expected result. The already accepted two mutant failures do
not need another HDL run to satisfy their separate clause. Closure need not
add another test ID, require alternate base for the hardwired CV wrapper,
or treat every protocol/topology as supported. P1-C and parent M1 remain
Open until those original workload and reusable qualification clauses are met.
