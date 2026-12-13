# P1-B public VHDL byte-select checkpoint — 2026-12-13

The selected VHDL Memory mask implementation had an internal renderer option
but no public validation route. This increment adds default-off
`--vhdl-memory-byte-select` to model-free `--validate` and the matching
`validate_wrapper_simulation(..., vhdl_memory_byte_select=True)` argument.
It requires a VHDL wrapper whose single `processorci_top` entity declares
one 4-bit `out` `core_sel` and, in Dual mode, one 4-bit `out` `data_mem_sel`.
Missing, wrong-width, wrong-direction and nonregular wrapper inputs reject
before the private build directory is created. Omitted CLI/API calls retain
their previous option values and the accepted Single/Dual rendered-top byte
hashes. This is a selected 32-bit VHDL bundled Memory path only.

The pure selection test passed once. It checked the public CLI forwarding,
unchanged default render hashes and three invalid wrapper declarations with
no HDL launch or build directory. One separate resource-gated GHDL
compile/run of the pinned generated NEORV32 wrapper then passed. The program
stored zero with `SB` at byte address 1 into a DATA word initialized to 5,
loaded that word with `LW`, and wrote the loaded 5 to the signature address.
The saved VCD replay in the focused test found exactly one selected DATA write
ACK at byte address 1 with mask `0010`, one DATA read ACK at address 0 returning
5, and one final DATA write ACK at `0x3C` with data 5. A whole-word write of
zero at the first store would have destroyed the expected readback.

Commands: the pure test returned **1 passed in 0.13 s**; the real selected
GHDL test returned **1 passed in 0.23 s** (elapsed 0.41 s, peak process RSS
53,188 KiB). Launch preflight recorded 19,968,688 KiB MemAvailable and
14,744,563,712 bytes free in `/tmp`. Python syntax and diff checks passed.
No other simulator or broad suite ran. The immutable generated wrapper and
source/tool pins are asserted by the test; its temporary raw build/VCD is
removed by pytest after the passing run.

This proves one selected real-core byte store and readback under immediate
ACK. It does not prove VHDL halfword or delayed behavior through the public
wrapper, arbitrary external memory, unified backing, or 64-bit VHDL support.
The direct Memory fixture separately covers selected byte/halfword and
delayed masked writes. P1-B stays Open under the frozen criterion and 13-ID
denominator.
