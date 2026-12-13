# Frozen P1-C closure audit after ACT fixed and seeded receipts

This audit reads the original `processorci_wrapper_roadmap.md` Phase 1 §1C,
T01–T09 and M1 wording, the frozen P1-C ledger row, and accepted saved
receipts. It changes no criterion or checklist. **Recommendation: P1-C Open.**
The new private ACT I-sw fixed1/2/5 and seeded receipts are positive
execution checkpoints, not a reusable public qualification matrix.

| Original case | Accepted boundary | Work still required for the frozen case |
| --- | --- | --- |
| T01 reset | A real CV32E40S reset/restart run completed, with no DATA writes during ten reset-clock samples and matched terminal GPRs. | The restart differs from cold execution at mtvec x8 and final RAM word 0x8358; establish independent reset-specific expected final state or correct the source, then rerun an exact reset-epoch oracle. |
| T02 fetch scaling | A pinned image/CORE ACK/RVFI replay passed at configured base zero for I-sw, I-beq and I-jal. | The selected wrapper hardwires boot address zero. Keep alternate base explicitly unsupported for it; qualify another declared wrapper only after a real selected boot-base binding and independent relocated image. |
| T03 stores | One mapped real I-sw package completes with source-bound accepted writes, RVFI stores, read responses and final RAM replay. | Cover the frozen several-distinct-pattern expectation with an independent per-test expected write/event oracle, then qualify the declared public wrapper/topologies; the private mapped harness is not itself the production gate. |
| T04 loads | One mapped I-lw package completes with 316 accepted DATA reads and matched responses. | Cover LB/LBU/LH/LHU and load-to-store dependencies with independently specified expected results, including sign/zero extension and byte lanes. |
| T05 masks | I-sb and I-sh real ACT runs reconcile bus/RVFI/final RAM; I-sh exercises masks 3 and C. | Finish explicit adjacent-lane/preserved-byte cases and the declared supported topology/width matrix. No cross-word halfword claim follows from I-sh. |
| T06 control | I-beq, I-jal and I-jalr mapped ACT runs complete; pure PC-flow checks and RVFI targets were added. | Show the frozen forward/backward, taken/not-taken and loop-completion set with an independent expected-flow oracle for each applicable branch class; preserve JALR's recorded-field limit. |
| T07 fixed delay | Private shared-RAM I-sw fixed1, fixed2 and fixed5 all complete with one terminal RVFI store, exact wait replay, accepted DATA/RVFI parity, read and final RAM checks. | Qualify the public selected wrapper and representative load/store/control workloads under these fixed delays; keep the private OBI parity correction and chosen backing explicit. |
| T08 seeded wait | Two identical-seed I-sw runs have identical raw stdout; a different seed changes waits while preserving all RVFI retirements/stores, normalized DATA responses, final GPR/RAM and printer bytes. | Extend to representative dependencies and split/unified declared profiles with a public per-test result. The two seed pairs establish deterministic variation only for this private I-sw fixture. |
| T09 dual memory | One selected real NEORV32 VHDL split-image directed read/store has two expected ACK pairs and a directed report. | Add independent CORE fetch and DATA-image mutation controls with unchanged instruction stream, explicit completion and final-state comparison; keep the declared backing choice separate from port count. |

The mapped CV32E40S case 1 and case 2 are **credible distinct broken-wrapper
counterexamples** to review under the existing criterion. Each exact mutant
passed an earlier signature smoke and retains a pinned separate source SHA.
Case 1 swaps a high-region read halfword, first changes DATA response 226
and RVFI order 215, then retires tohost 3. Case 2 zeroes an upper write-data
byte, first changes accepted write edge 3967 and RVFI order 2526, then
retires tohost 1 but has independently checked wrong terminal low 32-bit
x14/x15. The corrected map removed the old 0x10000000 RAM alias; all DATA
accepts pair with responses and the sole terminal CORE fetch is explicitly
outstanding. These source-bound facts support counting the two *mutants* as
separate failures after supervisor review. They do not retroactively qualify
the older A/B noncompletion receipts, nor close the workload and reusable
validator requirements.

The ACT ELF preloads every Sail signature word. Thus full signature equality
can hold even with no DATA ACK; retained selected-lane writes, RVFI stores,
read response reconstruction, control flow, printer and final state are the
execution-sensitive evidence. The present private ACT runner compares those
facts against pinned images and Sail final words but is not the public
per-case `--validate` gate with an independently stated exact accepted-event
plan across applicable packages. The shortest closure path is to finish the
specific T01/T04/T05/T06/T09 gaps above, materialize independent per-case
event/final oracles, run them through the reusable response-aware validator
on declared unified/split 32-bit profiles, then have the supervisor decide
the two mapped mutants against the unchanged P1-C row.
