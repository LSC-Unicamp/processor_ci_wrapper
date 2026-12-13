# P1-B selected VHDL byte masks — 2026-12-13

The original Phase 1 §1B criterion requires byte, halfword and word state.
Before this increment, `internal/memory.vhd` committed every write as a whole
32-bit word. `verification_top.vhd` declared `core_sel` and `data_mem_sel` but
did not bind them to either Processor output or bundled Memory. The selected
NEORV32 wrapper exposes both output masks; older VHDL fixture wrappers do not.

`Memory` now has a default-off `BYTE_MASK_OPT_IN` generic and a `sel_i` input
whose default is all ones. The omitted path still performs its original
whole-word assignment. The selected path captures the byte select with a
delayed request and writes only selected bytes at completion; the immediate
path applies the same byte mapping at its write edge. An unknown selected
mask fails at the sampling edge. The VHDL top renderer has a default-off
`byte_mask_opt_in` argument. When selected, it binds the Processor's CORE and,
for Dual, DATA select outputs to their Memory instances and enables both
generics. Omitted Single and Dual render hashes remain exactly
`d5373e72c77b6fce8dc98dffeb626977b0ec5940db92bc333bd0fb7ee8ff5bb0`
and `29d80ca68f4ea24ee2e16a02c36cdb39cb0d57a2022f3ac8c933c3f6b0f2cafc`.

One focused GHDL analysis, elaboration and run passed through the extended
`tests/test_memory_vhdl_response_delay.py` fixture. A full write, byte-select
write and halfword-select write returned `BBCCAA44` from both selected
zero-delay and two-cycle Memory instances, preserving the untouched bytes.
The omitted/default instance returned `BBCC0000`, confirming its whole-word
compatibility behavior. The test also checked the two selected top render
bindings and the omitted hashes. `pytest` reported **1 passed in 0.12 s**;
command elapsed time was 0.35 s and peak process RSS was 46,980 KiB. Launch
gates were 20,046,496 KiB MemAvailable and 14,810,337,280 bytes free in
`/tmp`. Python syntax and diff checks passed. No real-core run or full suite
was performed.

The renderer option is not yet exposed through the public validation CLI.
A selected generated top has only a source/render binding check here, not a
compiled or executed whole-wrapper check. A narrow next slice must forward
the option through `validate_wrapper_simulation` and its public CLI for
wrappers that declare both select outputs, fail closed for legacy wrappers
without them, and run one selected generated-wrapper compile/readback. Other
P1-B topology and width/mask coverage remains Open. The frozen checklist and
13 criteria are unchanged.
