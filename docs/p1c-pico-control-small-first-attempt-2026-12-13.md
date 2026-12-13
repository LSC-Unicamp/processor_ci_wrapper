# Wrapper-local small T06 first attempt — 2026-12-13

This bounded PicoRV32 Single program is a small deterministic Wrapper workload,
independent of ACT. Its source and hex image are pinned in
`scripts/p1c_pico_control_small.py`; the selected candidate is
`64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f`.
The source has a backward `BLT` loop, taken and untaken `BEQ`, a forward `JAL`,
a return `JALR`, a wrong-path store, one data write/read and a terminal store.

One resource-gated Verilator compile and short run completed with return codes
zero. The legacy runtime smoke passed, and the edge monitor found 28 accepted
requests and 28 matched completions. The DATA write/read at `0x100` both carried
7, the terminal write at `0x3c` carried 5, and the snapshot of x1/x2/x3/x5–x9
was `0x100,3,3,0x28,7,7,11,5`. Peak child RSS was 346,920 KiB and scratch
usage 1,726,068 bytes. Initial MemAvailable was 17,088,996 KiB, and `/tmp`
free space was 11,946,102,784 bytes. The [raw output](p1c-pico-control-small-first-attempt-2026-12-13.stdout.gz)
has SHA-256 `f6f6211613d76048d97dae2ea27104523c2f5078d8259da164c0734ce01e146d`;
the [first-attempt report](p1c-pico-control-small-first-attempt-2026-12-13.json)
has SHA-256 `ff7fc187d9968f51f32098fad6a2de4e4ee7e06a2e681ee726ba8451b400019d`.

The first oracle rejected external fetch index 5: it expected loop address
`0x0c`, but the selected core had already fetched fall-through word `0x14`
before the taken branch redirected it. Later it likewise fetched wrong-path
word `0x1c` without accepting the wrong-path store. External fetch is not an
exact retired instruction stream for this core. The source-derived control
oracle must allow those pinned read-only lookahead events while still checking
the independent DATA and terminal effects.

The program also places its terminal loop instruction at `0x3c`, the address
used by the terminal store. The store overwrites that instruction in unified
memory. The bounded first run cannot prove a legal post-terminal loop, so this
receipt remains **failed/partial** and does not close T06 or P1-C. A corrected
image moves the terminal path off `0x3c` and requires a separate fresh run.
Four focused pure controls, syntax and diff checks passed. The frozen checklist
and its criteria are unchanged.
