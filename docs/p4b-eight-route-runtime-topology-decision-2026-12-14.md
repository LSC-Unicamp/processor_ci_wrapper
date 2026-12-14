# P4-B selected-route runtime and backing decision — 2026-12-14

Reviewed at Wrapper `5bd4c54`, with the source-bound generation receipts
integrated at `31b3128`. This is an evidence decision for the owner's eight
P2-certified P4 routes, not a P4-B closure or a change to the frozen clauses.
The fixed source and candidate pins below are in the production staged
validators; the public repeat records are linked in the
[P2 route decision](p2-current-tip-route-closure-2026-12-14.md). The AHB
pins are the current values after `5bd4c54` changed its adapter guard.

| Selected route | Pinned source / candidate SHA-256 | Accepted selected runtime transaction | P4-B limit |
| --- | --- | --- | --- |
| PicoRV32 SV Wishbone Single | `08360509…ceb0622` / current P2 `ca6e1c13…86942b7` | The current-candidate focused check below now runs one 32-bit shared harness image: byte write at `0x104`, select `1`, then full-word readback `0xAABBCC05` there. The public staged P2-C verdict itself remains signature smoke. | The independent masked oracle is a separate same-candidate run after public opt-in promotion, not a condition of that public promotion. CPU physical storage, 64-bit conversion, system endian and reset cancellation remain unproved. |
| VexRiscv SV Wishbone Dual SIMULATION | `465818cb…1167b8f` / `af1499bc…2a5838547a22` | The [response-aware public run](p2c-vex-validated-public-promotion-2026-12-14.md) checks at least eight instruction responses at byte base `0x80000000`, two data responses at `0xF0001000`, full-word store/load of `42`, a 30-bit word to 32-bit byte-address shift on both endpoints, and reset quiescence before release. | Two independent sinks and external roles do not prove two physical RAMs. The tested addresses are distinct across roles. No masked subword, common-address split image, configurable base or reset cancellation is exercised. |
| AHB-Lite Single SV | `ec6fb895…029d33` / `97659c10…55c4e1cb` | [Public promotion](p2c-ahb-single-public-promotion-2026-12-14.md) checks one delayed NONSEQ SINGLE read at `0x1040`, select `F`, returning `0xA5C31D72`. | No selected write or memory state. The P4-A size/alignment guard does not create a backing transaction. |
| AHB-Lite Single VHDL | `5e4ec823…83c3f` / `7463735b…351f449` | Same fixed delayed read and checked response in VHDL. | Same absence of write, mask update and backing state. |
| AXI4-Lite Single SV | `91b93fdb…94568` / `7b8afa44…0fec7c` | [Public promotion](p2c-axi4lite-single-public-promotion-2026-12-14.md) checks a delayed write at `0x1040`, select `D`, followed by a read at `0x2084`, with independent fixed-response sink and held B/R. | No common-address readback or stored memory; the read payload is supplied by the sink. |
| AXI4-Lite Single VHDL | `ed03a164…511df6152` / `68490bd1…f611d193` | Fixed write at `0x1040`, select `E`, then read at `0x2080`, with checked two-request/two-ACK response. | Same distinct-address and non-storage limit. |
| Simple one-beat AXI4 Single SV | `ae48c166…68abee6` / `c642710b…78e14377ee` | [Public promotion](p2c-simple-axi4-single-public-promotion-2026-12-14.md) checks delayed write at `0x1040`, select `D`, then read at `0x2084`, with held responses. | Same distinct-address and non-storage limit. |
| Simple one-beat AXI4 Single VHDL | `938a9660…0b8d44016` / `21f09a84…8f9f9457bba59e1a0abeddddee83` | Fixed write at `0x1040`, select `E`, then read at `0x2080`, with checked two-request/two-ACK response. | Same distinct-address and non-storage limit. |

The abbreviated hashes are for orientation; the exact 64-digit pins are in
`core/p4b_generation_profile.py`, `core/vexriscv_dual_admission.py`,
`core/vexriscv_dual_staged_validation.py`, and the three named Single staged
validators. A generation receipt binds its candidate but does not turn a
fixed protocol sink into a memory. In particular, an independent sink has
separate control logic, not necessarily separate physical storage. The
[older Pico shared-memory result](p1b-picorv32-public-generated-single-2026-12-13.md)
had candidate `0425077c586313fa2a5e7060c3bf417074e673142169153dbeb6f4ce3b1b25ca`;
it was not transferred to the current candidate. The current-candidate run
below supplied its own transaction evidence.

## Current-candidate Pico masked transaction

After the source-only review, one [focused test](../tests/test_p4b_pico_current_candidate_masked_runtime.py)
generated and promoted the exact current Pico public opt-in candidate with
`p4b_profile=pico32-single-harness-v1`, then ran the promoted bytes through
the independent explicit `single_shared` validation harness using the pinned
masked program. Source/config/plan/candidate SHA-256 were respectively
`0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622`,
`2f39cae105d644105bb9940363bf0a7fd65526c74e88fbbd03cf63ecbae20518`,
`052f65d4e402fd49268a612dc5c2227a8c02f0202b73c6b70e60d63b66da16a5`,
and `ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7`.
The image SHA-256 was
`3151d29731ebef8e61e850f6fc3c12b2f968c5189cd1528d09256fc1a0a3d8f7`.

The real Verilator run produced 50 accepted and 50 completed CORE events;
the independent edge monitor and accepted-event reconciliation both passed.
Its seven checked data events included read `(0x100, 5)`, masked byte store
`(0x104, 0x05050505, sel=1)`, two full-word readbacks
`(0x104, 0xAABBCC05)`, and a full-word store/readback at `0xfc`. The upper
three bytes surviving the byte store are the memory-state oracle. No DATA
role or second Memory instance was compiled. The validation harness receipt
reports one 32-bit, 4096-byte, base-zero byte-addressed store, byte selects
and a rising memory clock; CPU physical backing, memory reset and startup
remain `unknown`. The separate run's stdout SHA-256 is
`78e4e7faed913c0dda4b56f48ed7ae20c8ca7683aefa0b4311e83dceb656e471`.

Preflight found 15,163,848 KiB `MemAvailable` and 5,730,476,032 bytes free
under `/tmp`. `MAKEFLAGS=-j1 P4B_PICO_CURRENT_MASKED=1 timeout 180 python3 -m pytest -q tests/test_p4b_pico_current_candidate_masked_runtime.py --basetemp=/tmp/wrapper-p4b-current-pico-mask-20261214`
passed 1/1 in 11.36 s. The retained `checkpoint.json`, bus stdout and exact
promoted candidate are under that test root. This test binds the same
candidate to a second explicit memory validation; the independent masked
oracle is not yet enforced inside the public opt-in promotion path.

## Same-candidate backing experiment

The smallest useful adapter experiment is an opt-in AXI4-Lite SV validation
bench for the **same** pinned core and candidate. One byte-addressed 32-bit
memory instance, with base zero and capacity through `0x2087`, can seed
different words at `0x1040` and `0x2084`; apply select `D` to the write at
`0x1040`; return the seeded `0x2084` word on the read; and check internally
that the changed word is exactly the selected-lane merge while the other word
is unchanged. The bench must check rising-edge request/response timing,
initial-reset quiescence, stable fields and no unsolicited ACK. A separate
P4-B opt-in staged verdict can pin this bench, source, adapter, tool and
unchanged candidate, then feed an explicit `single_shared` *harness* result
into the generation receipt before promotion. The existing P2-C validator
and omitted/default generation remain unchanged.

That experiment would directly strengthen clause (1) for one selected Single
backing and clause (2) for the actual masked write and independent read. It
would **not** be bus read-after-write: the selected core requests different
addresses, so its read cannot observe its write without aliasing `0x1040`
and `0x2084`. Such aliasing would falsify the declared address policy. A
backdoor check of the stored word is a state oracle, not a Processor readback.
The AHB fixtures cannot do this experiment because they issue no write.
None of the three selected Single adapter families can produce a same-address
read-after-write through its fixed source. A variant core source would change
its source and generated candidate identity and need a newly qualified P2
public route; a bench-only change cannot supply that missing transaction.

## Required support decision

| Choice | Consequence |
| --- | --- |
| Keep the approved eight exact source/candidate routes | Preserve the current P2 support decision and collect same-candidate backing checks where possible; the Pico masked readback above is the first current-candidate result. Keep P4-B **Open**: no physically split memory with common-address independent traffic, no selected adapter bus read-after-write, and no complete base/endian/reset/clock/startup matrix. This is the recommended immediate scope. |
| Replace or add selected source programs that perform same-address masked readback and distinct-role common-address traffic | Qualify each changed source/candidate through P2 observation, binding and validated public promotion before treating it as one of the declared P4 routes. This needs an owner decision on whether the eight routes are replaced or the support set grows. It can then support the frozen P4-B transaction clauses without pretending the old fixtures ran new traffic. |
| Treat a source-bound receipt or independent sink as proof of RAM topology | Would weaken frozen clauses (1) and (2); reject this interpretation. |

The supported width remains exact 32-bit identity on these eight jobs. The
synthetic 64-bit sliding-window evidence remains outside their public route
runtime. Unsupported 64-bit conversion profile requests already fail closed,
but no arbitrary conversion, selectable physical backing, configurable
system endianness or reset/clock-enable/startup policy is supported. The
Vex receipt's `endpoint_address_unit` is corrected to `byte`: its checked
plan separately records a *word-addressed CPU input* and the exact left
shift to the byte-addressed endpoint. Eleven focused pure P4-B profile tests
passed after that precision correction. The one new Pico HDL run is the
bounded current-candidate check above; no adapter backing run was made.

## Later simple AXI4 Single source requalification at `9760eca`

The [new current-source receipt](p2c-simple-axi4-single-stateful-requalification-2026-12-14.md)
replaces the two simple AXI4 Single source programs while preserving the same
selected profile, 21 direct connections and generated wrapper hashes. It
performs masked same-address write/readback against an explicit four-byte
harness backing at `0x1040`: SV `A1B233D4`, VHDL `12345644`. Two public
P2-C promotions per language and a changed-read-address preservation control
passed. The distinct-address limitation in the table above and the proposed
experiment applied to the earlier pinned source, not these newly qualified
source bytes. This new finite readback strengthens the selected Single
transaction slice of P4-B; it does not establish CPU physical backing, split
memories, configurable base/endian, or reset/startup policy. P4-B remains open.

## Later AXI4-Lite Single requalification

The [selected AXI4-Lite Single backing checkpoint](p4b-axi4lite-single-selected-backed-readback-2026-12-14.md)
supersedes the AXI4-Lite SV/VHDL table rows above for the changed exact
fixture sources. Those routes now have same-address byte/halfword masked
readback through one verified validation-harness store and a source-pinned
P4-B backing receipt. The old distinct-address rows remain the evidence
boundary for the earlier fixture hashes. P4-B remains Open for split
backing and the other machine parameters listed in the newer checkpoint.

## Later Vex Dual split-image requalification

The [selected Vex replacement program](p4b-vex-selected-split-image-requalification-2026-12-14.md) supersedes the earlier Vex row's distinct-address limitation. Its instruction ROM and a separate eight-word data image return different values from the same external byte address `0x80000000`; the CPU retires the data value, then completes the original uncached store/load. The public validator requires the split-image marker, and two validated promotions reproduced the unchanged generated wrapper digest. This verifies `dual_separate` for the explicit **harness** only. CPU physical storage and the unselected machine settings remain unknown; P4-B remains Open.
