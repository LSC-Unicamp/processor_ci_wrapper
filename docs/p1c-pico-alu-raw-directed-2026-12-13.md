# Real PicoRV32 ALU and repeated RAW checkpoint — 2026-12-13

This finite P1-C workload uses the selected real 32-bit PicoRV32 Wishbone
core, its already accepted test-only Single bridge and one shared memory.
`tests/fixtures/p1c_pico_alu_raw.S` was assembled with
`riscv32-unknown-elf-as -march=rv32i -mabi=ilp32` and linked at address zero;
the committed 66-word hex image is separately SHA-pinned. The test also pins
the core, selected config, original bridge, memory, top, C++ harness and
Verilator bytes through the existing Pico source preflight. It copies the
bridge into an isolated build root and adds only a test-only terminal GPR
snapshot of the selected core's register array. No production RTL or public
generation path changed.

The program sets operands 7 and 11, executes ADD/ADDI/SUB, left and right
logical shifts, arithmetic right shift, XOR/OR/AND, then writes 18 to
`0x100`, reads it twice, derives 36 from those two loads, writes/reads 36 at
`0x104`, writes/reads 25 at `0xfc`, and finally writes the legacy smoke value
5 to `0x3c`. The independent expected x4–x16 sequence is
`18,11,44,22,22,25,15,2,18,18,36,36,25`. The expected eight data events
are in `tests/test_p1c_picorv32_alu_raw.py`; they include both repeated RAW
reads, the three distinct final word values and the terminal store.

One resource-gated Verilator compile/run passed. The initial MemAvailable was
17,386,116 KiB and `/tmp` free space was 12,494,499,840 bytes, exceeding the
12 GiB/4 GiB launch thresholds. The focused pytest passed in 5.59 s;
`/usr/bin/time` reported 5.84 s wall and 347,432 KiB peak process RSS.
The saved receipt records exact compile/run argv, two zero return codes,
5.528/0.005 s stage times and 1,762,698 scratch bytes. The pre-edge monitor
reported 70 accepted and 70 completed Wishbone events with no first mismatch.
All eight selected data events, full write selects and the terminal x4–x16
snapshot matched their expected values. The production validator returned
`pass` with `smoke_only=true` and `directed_validation=unknown`; the separate
fixture oracle supplies this bounded directed result.

The immutable compressed [raw stdout](p1c-pico-alu-raw-2026-12-13.stdout.gz)
has SHA-256 `e5de9b4efc7a0859c16ec41d5f17ba8879485f7a27daeab9922da56bae190397`.
The [saved summary](p1c-pico-alu-raw-2026-12-13.json) has SHA-256
`c8062250d8220f554e01a1f1e1e058d5a34dfc1efc4e3f1a0e3427657eb14a2c`;
the unabridged local checkpoint is retained at
`/tmp/p1c-pico-alu-raw-run-1213/checkpoint.json` with SHA-256
`1f71b151a9d249e474f913c52b18d077c5051a4f520a9dbf926900d88f67feed`.
Two focused source/saved-replay tests passed after the HDL run. Syntax and
diff checks passed.

This qualifies one native test-only Pico Single program. SRAI used a positive
operand here, so signed negative shift behavior is not tested. It does not
qualify public generated Pico output, split backing, other cores, or a reusable
new-candidate T01–T09 route. P1-C and M1 remain Open under the unchanged
frozen checklist.
