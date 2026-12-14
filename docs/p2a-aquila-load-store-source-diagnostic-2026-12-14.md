# Aquila load/store source diagnostic

This reviews the accepted negative [load/store checkpoint](p2a-aquila-native-load-store-2026-12-14.md)
at Wrapper `9034871`. No HDL build or simulation was repeated. The saved
run has no VCD/FST. Its raw output records instruction responses at cycles
7, 9 and 11 for addresses 0, 4 and 8, a native data read at cycle 12 and
its response at 13, then no store by the 120-cycle bound.

The instruction words are valid RV32 encodings: `0x00002083` is
`lw x1,0(x0)` and `0x00102223` is `sw x1,4(x0)` (opcode `0x23`,
funct3 `010`, rs1 `x0`, rs2 `x1`, S-immediate 4). The patched
`aquila_top.v:186-203` wires the low instruction/data words and the two
`done` inputs directly to `core_top` ready inputs, while lines 215-221
forward the core instruction/data request, address, direction and write
data to native top ports.

There is a concrete **responder ambiguity**. The fixture at
`tests/fixtures/p2a_aquila_native_load_store_tb.sv:62-69` sends an
instruction response only when `M_IMEM_addr_o != last_imem_addr`. That
condition is not a request/response rearm rule: the core's
`core_top.v:419` instruction request is driven by its fetch state, and
`program_counter.v:126-127` holds the address when stalled. In particular,
`core_top.v:320-322` stalls the pipeline while either instruction ready is
low or the data fetch waits. Its data state waits for `data_ready_i` at
lines 390-411 and may remain in `d_STALL` while instruction ready is low.
Thus a request for address 8 after the cycle-11 response could be held or
reissued at the *same address* and permanently ignored by the fixture.
The log only proves no further **different-address response**; it does
not prove that `M_IMEM_strobe_o` fell or that the core stopped requesting.
The saved output cannot distinguish this responder deadlock from a core
stall/handshake defect. It also cannot show load writeback or store decode.

One bounded discriminating follow-up: repeat only this pinned native test
with an instruction responder that rearms after its `done` pulse falls,
then accepts a fresh `M_IMEM_strobe_o` even at the same address. At each
rising edge around cycles 9-18, record top `M_IMEM_strobe_o`, address and
`M_IMEM_done_i`, plus core `iS`, `dS`, `stall_instr_fetch`,
`stall_data_fetch`, `pcu_pc`, `exe_re`, `exe_we`, `data_ready_i`, and
`M_DMEM_strobe_o/rw/addr/data`. If a repeated address-8 request receives
a fresh response and a later store at address 4 carries `0x11223344`,
the earlier failure was at least partly caused by address-only suppression.
If no repeated request occurs, or requests resume but the store still does
not appear, classify the first stalled state from these exact signals.
No AXI, retirement or P2-A closure follows from either outcome alone.
