# PicoRV32 signed SRAI ALU/RAW requalification — 2026-12-13

The accepted positive-operand Pico ALU/RAW image and its fresh-candidate
receipt remain unchanged. A new `signed_srai` selection uses the same real
PicoRV32 core, native Single bridge, 22-instruction shape, terminal monitor
and one shared backing. The new assembled image differs from the earlier one
at exactly instruction words 1 and 2: x2 becomes 29 and x3 becomes -11.
`ADD` still yields x4=18, while `SUB` now yields x5=-11. The unchanged
two-bit left shift produces x6=`0xffffffd4`; logical right shift gives
x7=`0x7fffffea` and arithmetic right shift gives x8=`0xffffffea`.
A logical-shift implementation of SRAI would fail this independent GPR
expectation. XOR/OR/AND, repeated load-after-store and terminal stores retain
their exact separately specified results, with the final word at `0xfc`
now `0xffffffe7`.

The new source and image hashes are pinned in the qualifier:

| Input | SHA-256 |
| --- | --- |
| `tests/fixtures/p1c_pico_alu_raw_signed.S` | `01f643a0e651ead6bea38977284c99171764f51f00925c78f157739c49e72a27` |
| `tests/fixtures/p1c_pico_alu_raw_signed.hex` | `22309d2963dc345cf7bb22fef50336bf93947c7d1290db7bce767d5faad314ce` |

One fresh resource-gated run used the already pinned native bridge SHA
`64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f`
with `--profile signed_srai`, an isolated root and an exclusive result path.
Preflight had 17,277,392 KiB MemAvailable and 12,326,584,320 bytes free in
`/tmp`. One Verilator compile and one short run exited zero in 5.797/0.004 s;
overall wall time was 5.93 s, peak process RSS 347,256 KiB, and scratch was
1,765,709 bytes. The [versioned result](p1c-pico-signed-srai-2026-12-13.json)
has SHA-256 `35c04824476b0987871ea36798f62bcfce4a770a9a1d599afd8956bfc11f06b2`;
the [raw stdout](p1c-pico-signed-srai-2026-12-13.stdout.gz) has SHA-256
`d53f394df2fb5f361ae761f49a8c23079668ef67476e72657506bf3323cc247e`.
The report pins source bytes, exact argv, candidate and private observer
hashes, output hashes and resource preflight.

The independent monitor found 70 accepted and 70 completed Wishbone edges,
eight selected DATA effects, full write select, one terminal store of 5,
and no first mismatch. The terminal x4–x16 snapshot was
`18,0xfffffff5,0xffffffd4,0x7fffffea,0xffffffea,0xffffffe7,0xfffffffd,16,18,18,36,36,0xffffffe7`.
Five focused pure controls passed after the run, including replay of both
immutable profiles and rejection of the old positive trace under the new
expected data plan. Syntax and diff checks passed. The production validator
still labels its target-signature result smoke only; the finite qualifier
returns `directed` from the independent bus/register/final readback oracle.

This resolves the positive-only SRAI ambiguity for the selected program.
Generated Pico wrappers, other cores and topologies, and the complete
reusable T01–T09 matrix remain outside this checkpoint. P1-C/M1 stay Open;
the frozen checklist and criteria were not changed.
