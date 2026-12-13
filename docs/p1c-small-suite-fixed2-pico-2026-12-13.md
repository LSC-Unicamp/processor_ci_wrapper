# Small Wrapper directed suite: selected Pico fixed wait — 2026-12-13

Phase 1 §1C and frozen T01–T09 apply to small deterministic Wrapper workloads.
ACT conformance packages belong to ProcessorCI Tests and are not required by
this selected small-suite plan. The accepted PicoRV32 native Single candidate
route already checks ALU dependencies, distinct SW payloads, repeated LW after
SW, independent final readbacks, terminal GPRs and exact accepted/completed
Wishbone edges. Its signed variant distinguishes SRLI and SRAI on a negative
operand. The selected NEORV32 VHDL split-image T09 candidate route checks
separate CORE/DATA backing with a data-image mutation.

| Frozen case | Small selected profile | Remaining small-suite gap |
| --- | --- | --- |
| T01 | Reset-held/reasserted profile is available as a separate CV test, but its current ACT image is outside this small suite. | One small reset/restart program with no reset writes and post-reset final state. |
| T02 | Pico program fetches from configured base zero. | Alternate base is unsupported for its hardwired reset address; another declared selectable base needs a small relocation case. |
| T03 | Pico SW effects 18 and 36, plus signed profile `0xffffffe7`; exact DATA values and final readbacks. | Route a generated candidate through the same profile before claiming generated-wrapper coverage. |
| T04 | Pico repeats LW from `0x100`, checks dependent sum and readback from `0x104` and `0xfc`. | Small LB/LBU/LH/LHU and sign/lane cases remain. |
| T05 | No small real-core SB/SH program in the selected candidate route. | One adjacent-lane preservation program with final memory oracle. |
| T06 | Pico terminal JAL loop is checked for bounded completion. | Small forward/backward branch and JALR choice with independent expected path. |
| T07 | This increment selects fixed two-cycle ACK on the same Pico candidate and program. | Fixed one/five delays remain for the minimum T07 schedule after this profile is reviewed. |
| T08 | No selected small real-core seeded schedule in the candidate route. | Repeat one seed and vary another while requiring the same architectural and final state. |
| T09 | Selected real NEORV32 split-image directed candidate and mutation control are accepted. | Other split cores/backings remain explicit profile limits. |

The fixed-two profile is default-off. It passes only
`-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=2` to the pinned SV memory harness, uses a
fresh isolated build root, and retains the same candidate SHA, image, source
pins and independent GPR/DATA plan. Its pure oracle requires each ACK exactly
two rising edges after the request's first sampled edge; the Wishbone monitor
checks held fields and no unsolicited response, and the accepted-event parser
checks one completion per accepted event. A final loop fetch at PC `0x54` may
remain outstanding at the finite stop, but is never counted as complete; an
earlier or DATA outstanding request fails. No production memory default or
frozen checklist criterion changes.

## Bounded real result

One fresh Verilator compile and one short run passed for the pinned PicoRV32
Single candidate `64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f`.
The selected signed program, core, harness, monitor and tool SHA-256 values are
recorded in [the immutable run report](p1c-pico-small-fixed2-2026-12-13.json)
(file SHA-256 `656b7ebf740964a9c341df0e37cfe8537015e6a239dd51207326b727fab17c48`).
The paired [raw stdout](p1c-pico-small-fixed2-2026-12-13.stdout.gz) has archive
SHA-256 `db31a98ac646f44dd6253634397866878176dd286c85f9a35e086d68097f80ef`
and uncompressed SHA-256 `f4442bddfc9238ec3878e639e4282266a2fd1fb3cfb5403ab61a2d5fceb1f79a`.
The command selected `--profile signed_srai --wait-profile fixed2`, an isolated
run root and the single `-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=2` compile flag.

The independent replay found 50 accepted WB requests and 50 matching
completions, each ACK exactly two rising edges after its first sampled request;
there was no terminal outstanding request in this run. The existing directed
oracle matched all eight selected DATA effects and final x4–x16 values,
including negative-operand SRAI versus SRLI. First mismatch is null. A saved
trace mutation that advances an ACK fails at `fixed2.delay`. Seven focused
pure tests pass. The compile took 5.429 s, the run 0.005 s, peak child RSS was
346,776 KiB and scratch use was 1,766,819 bytes. Preflight saw 17,175,416 KiB
MemAvailable and 12,158,398,464 free bytes in `/tmp`.

This qualifies one selected candidate and one fixed wait schedule. The
signature smoke result remains `smoke_only`. P1-C and M1 remain Open for the
remaining small-suite cases and reusable selected-candidate matrix.
