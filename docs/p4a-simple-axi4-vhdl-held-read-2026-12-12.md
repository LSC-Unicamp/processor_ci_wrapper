# P4-A simple VHDL AXI4 held-read response

The focused fixture `tests/test_p4a_simple_axi4_vhdl_read_hold.py` pins
`internal/axi4_to_wishbone.vhd` at SHA-256
`60e104269a9ddd676cd26ffa893e865fe67bfa8d54fcdbfefb64bf67b589e8db`.
It instantiates the existing `axi4_to_wishbone_simple` with 32-bit data
and one independent WB read sink. The sink waits for two stable falling-edge
request samples, returns `WB_RDATA=0x11223344` with ACK, then changes
`WB_RDATA` to `0xDEADBEEF` after the request drops. RREADY remains low.

One GHDL 6 VHDL-2008 analysis, one elaboration and one short run passed the
negative oracle on 2026-12-12. The WB sink saw one read request at
`0x2000`; the monitor counted one qualified ACK. After ACK, RVALID stayed
high with RREADY low, but AXI_RDATA followed the released WB value and
became `0xDEADBEEF` instead of retaining the ACK value `0x11223344`.
The first observed mismatch is the held read-response `RDATA` field.
The run reported
`VHDL_SIMPLE_AXI_READ_MISMATCH expected=0x11223344 actual=0xDEADBEEF requests=1 acks=1`.
The fixture also checks the request address, read direction, stable pending
request, returned ID, success response and one response retirement.

This confirms the source deduction in [the simple adapter audit](p4a-axi4-simple-adapter-boundary-2026-12-12.md):
the VHDL combinational response path drives AXI_RDATA from live WB_RDATA
(`internal/axi4_to_wishbone.vhd:117-124`) while RVALID is held in the read
response state (`internal/axi4_to_wishbone.vhd:170-185`). The SV module
has a separate read-data register (`internal/axi4_to_wishbone.sv:85-88,153-155`),
but no paired SV runtime claim is made here.

The result concerns one one-beat synthetic read and one delayed-ACK sink.
It does not establish a full AXI4 protocol profile, a real-core outcome,
or any burst behavior. The module and templates were not edited; P4-A
remains Open. The unsupported simple adapter must not be promoted on the
basis of this negative fixture.
