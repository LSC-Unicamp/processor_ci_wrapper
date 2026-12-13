# Small PicoRV32 subword workload checkpoint — 2026-12-13

This is one selected 32-bit Single Wishbone Wrapper-local workload for Phase 1
§1C T04/T05. It is separate from ACT, which belongs to later ProcessorCI
tests. P1-C remains Open for the other frozen small-workload clauses. The
frozen checklist and 13-ID denominator were not changed.

The authored [21-instruction program](../tests/fixtures/p1c_pico_subword_small.S)
initializes word `0x100` to `0x11223344`, writes byte `0xff` into lane 1,
writes halfword `0x8765` into lanes 2–3, performs signed and unsigned byte and
halfword loads plus a full-word readback, copies the result to `0x104`, reads
it back and terminates with the existing `5` store to `0x3c`. Its assembly
SHA-256 is `5affd85ff838b0d2934191b31e729a61ccc67950d4f3735da89cc41273bbde8b`.
The 64-word [hex image](../tests/fixtures/p1c_pico_subword_small.hex) SHA-256 is
`c1b020de784c187dc497b1d697d9a32d9d5f1fe62bc1fdb789d3c843dc939b5b`.
It was assembled with `riscv32-unknown-elf-as -march=rv32i -mabi=ilp32`, then
converted to a little-endian binary with `riscv32-unknown-elf-objcopy -O binary`
and padded to 64 instruction words. The original selected candidate
`tests/fixtures/p1b_picorv32_native_single.sv` has SHA-256
`64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f`.
The qualifier pins the core, config, harness, memory, monitor and tool bytes
before compiling and rejects changed or nonregular inputs.

One fresh isolated Verilator compile and one short runtime completed. The
[immutable report](p1c-pico-subword-small-2026-12-13.json) SHA-256 is
`3f614a53440e4170c7e7874a546d4fd20cb137abd728b85c3f1da2f49e3ae388`;
the [raw stdout archive](p1c-pico-subword-small-2026-12-13.stdout.gz) SHA-256
is `f21b4460bc3a746fd15cac207d4c4cdb68d2103830776dddfab6e4af6ab8e1ae`,
and its decompressed stdout SHA-256 is
`cabe72af72090831a2ed1d1787f53c6dadaa2a67b17815f8eff841367a75d40e`.
The report retains exact compile/run argv, source pins, runtime paths, return
codes, timing, memory preflight and scratch size. The compile took 5.437 s,
the run 0.004 s, peak child RSS was 347,376 KiB, and scratch was 1,766,835
bytes. Preflight saw 17,016,300 KiB available memory and 11,950,116,864 free
bytes in `/tmp`.

The independent replay accepted exactly 71 Wishbone requests and paired all
71 with ordered completed response and accepted-event records. The selected
data-side plan matched all 13 effects. In particular, the masked stores were
`(0x100, sel=2, data=0xffffffff)` and
`(0x100, sel=c, data=0x87658765)`, yielding final word
`0x8765ff44` while preserving the low byte `0x44`; a full-word readback and
copy/readback at `0x104` returned that exact word. All seven subword load
responses returned the same correct backing word to Pico, whose terminal
registers distinguish LB/LBU and LH/LHU: x5=`0xffffffff`, x6=`0xff`,
x7=`0xffff8765`, x8=`0x8765`, x9=`0xffffff87`, x10=`0x87`.
The final register snapshot x1–x13 and the terminal store matched the
independent plan. The byte-level final state is reconstructed from completed
masked writes and corroborated by full-word loads; it is not a direct
post-run memory-array dump. The first mismatch is null. A changed signed-load
terminal register fails the pure replay at `terminal.gprs`; one focused replay
test, syntax check and diff check passed. The legacy signature remains
`smoke_only` and no broader core/protocol or milestone claim follows.
