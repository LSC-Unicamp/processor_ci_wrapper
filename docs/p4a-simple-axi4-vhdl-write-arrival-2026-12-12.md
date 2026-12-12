# P4-A simple VHDL AXI4 write-arrival boundary

The focused fixture `tests/test_p4a_simple_axi4_vhdl_write_arrival.py` pins
`internal/axi4_to_wishbone.vhd` at SHA-256
`37c717153d5e495ee708a3c8a570c5400ee34a9c19b9c786fdfe6047a313d28e`.
It uses one synthetic master and an independent WB sink that ACKs after
two stable falling-edge samples. The sink checks write address `0x1000`,
data `0xA1B2C3D4`, select `0xD`, and one qualified ACK.

One GHDL 6 VHDL-2008 analysis/elaboration and two short runs passed on
2026-12-12:

| Run | Selected VALID sequence | Observed bounded result |
| --- | --- | --- |
| Control | AWVALID and WVALID high together for one edge | One WB write and one delayed ACK; BVALID with BID `5` and success response persisted while BREADY was low, then retired once. Marker: `VHDL_SIMPLE_AXI_SAME_CYCLE_PASS requests=1 acks=1 bid=5`. |
| Split arrival | AWVALID high alone for one edge, then WVALID high alone for one edge | No WB request, ACK or B response through four additional bounded edges. Marker: `VHDL_SIMPLE_AXI_SPLIT_UNSUPPORTED requests=0 acks=0 bvalid=0`. |

This pairs with the SV result `96b1313` and confirms the VHDL source
selection at `internal/axi4_to_wishbone.vhd:140-147,217-242` for these
two sequences. It does not establish AXI READY/VALID handshake timing:
the VHDL module registers READY outputs in its capture process, and the
fixture counts WB requests and responses rather than asserting an AXI
transfer was accepted at a particular edge. Independent AW/W arrival is
not supported by this simple module. The module and templates were not
edited; no full AXI4, burst, real-core or P4-A pass is claimed.
