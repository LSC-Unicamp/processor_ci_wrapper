# P1-A profiled public VHDL AXI4-Lite Dual recovery

The focused fixture pins seven current source files and renders two true
opt-in VHDL adapters from the authored `lite32-serial-okay-cancel-v1` Dual
profile. Generated config, Processor, wrapper and corrected bench SHA-256:
`0e14b1be57645e699f83c5dc821d5044a808bbdf8b0ddd0d691538bf6ebce52c`,
`fcd87a41ba984fee5276622f0aba57f7cf4d1e2fad55e6e60c1b5051ffc84f1c`,
`ca88a7f68972c59bed8f8461b345f63c61cecbbafc719719a1e21c66fe4843e7`,
and `e8dff7357e1a35e29140b61e9e7469bd01895583c367d99af6038199814a4daa`.

The first GHDL analysis/elaboration succeeded, but simulation reached its
400 ns watchdog. The [first receipt](p1a-axi4lite-public-vhdl-dual-first-receipt-2026-12-13.json)
is SHA-256 `fe381adead7a97e91ae9d45c8b5d5f710535feb054bdd60b18eaa3982ef9fa5b`.
The bench waited for two independent sink sample counts to equal three on
the same delta cycle. The successful retry shows counts three and four at
the reset decision. The targeted correction waits until both are at least
three with an upper bound of five; no RTL or source pin changed.

The authorized one-setup retry passed GHDL-2008 analysis, elaboration and a
225 ns run with assertions enabled. Peak process RSS was 7592/9216/12396
KiB, with 26277 final scratch bytes. The [passing receipt](p1a-axi4lite-public-vhdl-dual-recovery-receipt-2026-12-13.json)
is SHA-256 `af8c02884cea2add01dda28a275879425842b534d683b41f7f4a2f120ee3475c`.
The independent sinks sampled three old core partial-write requests and
four old data full-select reads, then reset canceled both with zero old
ACKs. During the gap, no WB request, ACK or AXI response appeared. After
reset, a fresh core full-select read and data partial write each held a
stable WB request for three samples, received one separate delayed ACK,
and produced exactly one accepted R or B response. Both responses were
held through three READY-low samples. Core handshakes were old AW/W/data
AR 1/1/1 and fresh core AR/data AW/W/R/B 1/1/1/1/1. There was no first
field or count mismatch.

This completes one generated VHDL Dual cooperative cancellation and recovery
combination. An old untagged ACK after a new WB request remains excluded
by the finite profile because the adapter has no transaction identity to
distinguish it. W-before-AW, same-role overlap, unaligned/wider/error and
burst/LAST variants remain excluded. P1-A remains Open pending the
cross-protocol frozen-clause decision; the frozen checklist, ledger and gate
IDs were not edited.
