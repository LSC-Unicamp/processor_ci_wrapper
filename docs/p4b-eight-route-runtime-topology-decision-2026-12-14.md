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
| PicoRV32 SV Wishbone Single | `08360509…ceb0622` / current P2 `ca6e1c13…86942b7` | An [earlier public generated Single run](p1b-picorv32-public-generated-single-2026-12-13.md), with candidate `0425077c…b1b25ca`, uses one 32-bit shared harness image: byte write at `0x104`, select `1`, then full-word readback `0xAABBCC05` there. The current P2 staged public verdict is signature smoke. | The masked readback is **not** a current-candidate runtime oracle: its candidate hash differs. CPU physical storage, 64-bit conversion, system endian and reset cancellation remain unproved. |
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
separate control logic, not necessarily separate physical storage. The Pico
shared-memory result is valuable bounded evidence on the same real source,
but its older candidate identity must not be silently transferred to the
current selected P2/P4 job.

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
| Keep the approved eight exact source/candidate routes | Preserve the current P2 support decision and collect same-candidate backing checks where possible, including a Pico masked readback on the current candidate. Keep P4-B **Open**: no physically split memory with common-address independent traffic, no selected adapter bus read-after-write, and no complete base/endian/reset/clock/startup matrix. This is the recommended immediate scope. |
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
passed after that precision correction; no new HDL run was made for this
decision.
