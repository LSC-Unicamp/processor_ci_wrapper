# P1-B SV 64-bit DATA width admission — 2026-12-13

The public validator selected a 64-bit DATA Memory by setting
`RVBENCH_DATA_MEM_WIDTH=64`, but did not check the wrapper's DATA port widths.
The accepted synthetic split fixture declares an 8-bit DATA byte select and
64-bit write/read data. A 32-bit wrapper declares 4/32/32 instead; silently
padding or truncating those ports under permissive Verilator warnings would
not establish a supported 64-to-32 conversion.

For explicit SV `data_memory_width=64`, the validator now requires Dual mode,
one regular ANSI `processorci_top` source, and exact DATA declarations:
`output data_mem_sel[7:0]`, `output data_mem_data_out[63:0]`, and
`input data_mem_data_in[63:0]`. It strips comments and rejects missing,
wrong-direction, or wrong-width ports before build-directory work. The
omitted/default 32-bit route does not enter this guard. This is a finite
source declaration check, not a general SystemVerilog parser or proof of
internal signal flow. Other non-32/64 widths retain their pre-existing
behavior pending an explicit support decision.

The focused pure test passed **2 cases in 0.04 s**. It admitted the pinned
8/64/64 synthetic fixture; rejected a 4/32/32 SV fixture and one-at-a-time
width mutations before build; and confirmed the 32-bit route still reached
its mocked compile step. The pinned selected NEORV32 wrapper is VHDL, so its
64-bit request is rejected by the existing VHDL 32-bit-only check before
build. Python syntax and diff checks passed. No simulator, model, or broad
suite ran.

Physical split or unified backing topology remains unknown for real cores;
two named CPU role groups and `two_memory` metadata alone do not prove two
physical stores. P1-B and P4-B stay Open. No frozen checklist or criterion
was changed.
