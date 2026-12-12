# P4-A simple SV AXI4 write-arrival boundary

The focused fixture `tests/test_p4a_simple_axi4_sv_write_arrival.py` pins
`internal/axi4_to_wishbone.sv` at SHA-256
`4fc2bf8117c14e8395cb50b487951682929d3f463fd3c9fac8900405a5e0d46a`.
It uses one synthetic master and an independent WB sink that ACKs after
two stable falling-edge request samples. The sink checks write address
`0x1000`, data `0xA1B2C3D4`, select `0xD`, and one qualified ACK.

One Verilator compile and two short runs of the same executable passed
on 2026-12-12:

| Run | Selected VALID sequence | Observed bounded result |
| --- | --- | --- |
| Control | AWVALID and WVALID high together for one edge | One WB write and one delayed ACK; BVALID with BID `5` and success response persisted while BREADY was low, then retired once. Marker: `SV_SIMPLE_AXI_SAME_CYCLE_PASS requests=1 acks=1 bid=5`. |
| Split arrival | AWVALID high alone for one edge, then WVALID high alone for one edge | No WB request, ACK or B response through four additional bounded edges. Marker: `SV_SIMPLE_AXI_SPLIT_UNSUPPORTED requests=0 acks=0 bvalid=0`. |

This confirms the simultaneous-VALID selection visible in
`internal/axi4_to_wishbone.sv:99-105,157-169` for these two sequences.
It does not establish AXI READY/VALID handshake correctness: the module
registers READY outputs in the capture process, and this fixture counts
accepted WB requests and responses rather than asserting an AXI transfer
was accepted on a particular edge. Independent AW/W arrival is not
supported by the selected simple module. The module and templates were
not edited; no full AXI4, burst, real-core or P4-A pass is claimed.
