# Wrapper-local small T06 corrected result — 2026-12-13

The earlier [first attempt](p1c-pico-control-small-first-attempt-2026-12-13.md)
remains a failed, partial receipt. This separate bounded run used a corrected
small PicoRV32 Single program. The `0x3c` terminal data address now lies in
padding; terminal code is at `0x48` and the stable loop is at `0x4c`.
The source fixture SHA-256 is
`84177da8bc6370c87d546abb9c7f025c2089925996010e1a96a4d1887d57b67e`;
the 65-word image SHA-256 is
`ef6dfa2dfdb99be238a43ce48da6c24d3b1ccdb3b06fb7ff1f006018275e5aa5`.
The selected candidate SHA-256 remains
`64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f`.

One fresh Verilator compile and short run passed with zero return codes in
an isolated root. Initial MemAvailable was 17,039,516 KiB and `/tmp` free
space was 11,936,653,312 bytes. Compile and runtime took 5.472 and 0.005 s;
peak child RSS was 347,492 KiB and scratch use 1,727,799 bytes. The raw
[stdout archive](p1c-pico-control-small-corrected-2026-12-13.stdout.gz)
has SHA-256 `98b7b5f793c12e76e1c2bc9af67c2cbe7abb77aeddd2e1732a5887b0c30c3c07`;
the [structured receipt](p1c-pico-control-small-corrected-2026-12-13.json)
has SHA-256 `a9b482278b9b4e6c5989b45cec65041d94511e424edf42982ace9c89c4f0df45`.

The independent oracle paired all 31 accepted Wishbone requests with exactly
31 completions and checked the returned instruction word at each fetch. The
source path executes the backward `BLT` twice and falls through once, leaves
`BEQ x2,x0` untaken, takes `BEQ x2,x3`, jumps forward with `JAL`, and returns
backward with `JALR`. The selected core also issued read-only fall-through
fetches at `0x14` and `0x1c`; the checker allows only the pinned lookahead
positions and does not treat those fetches as retired instructions. The
wrong-path store at `0x20` never completed. Data `0x100` was written with 7
and read back as 7. The sole terminal write at `0x3c` carried 5, with x1/x2/x3
and x5–x9 equal to `0x100,3,3,0x28,7,7,11,5`. Four subsequent loop fetches
at `0x4c` returned the unchanged `JAL` word. First mismatch is null.

Five focused pure checks passed, including a wrong-path fetch and terminal
register mutation, plus syntax and diff checks. The legacy tohost pass remains
`smoke_only`; the separate response/path/final-state oracle promotes this one
selected candidate to `directed`. T06 is covered at this exact 32-bit Single
profile, while P1-C and M1 require the other frozen small workloads and a
reusable selected-case result. No ACT package or frozen checklist row changed.
