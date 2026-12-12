# P4-A simple SV AXI4 request/handshake order

The focused fixture `tests/test_p4a_simple_axi4_sv_handshake_order.py`
pins `internal/axi4_to_wishbone.sv` at SHA-256
`4fc2bf8117c14e8395cb50b487951682929d3f463fd3c9fac8900405a5e0d46a`.
It samples AXI VALID and READY together at each rising edge before
registered READY outputs update, and uses an independent WB sink to
observe the first request at the following falling edge. The sink waits
for two stable samples before ACK.

One Verilator compile and two short runs passed the negative oracle on
2026-12-12:

| Case | First WB request | AXI handshakes at that point | Later bounded result |
| --- | --- | --- | --- |
| Write, AWVALID/WVALID together | Write at `0x1000`, data `0xA1B2C3D4`, select `0xD` | AW=0, W=0 | The READY pulses were sampled on the next rising edge; one delayed WB ACK and one B response followed. |
| Read, ARVALID alone | Read at `0x2000` | AR=0 | The READY pulse was sampled on the next rising edge; one delayed WB ACK and one R response with `0xC0FFEE12` followed. |

Thus the simple SV module launches WB before the matching AXI transfer
has been accepted by a sampled VALID/READY handshake in both selected
cases. The first mismatch is request ordering at the first WB request,
before any ACK or response. The fixture checks exact WB fields, one
qualified ACK and one response retirement, but these later events do not
repair the early launch.

The observed order follows the source: IDLE chooses a request from VALID
inputs and changes state (`internal/axi4_to_wishbone.sv:99-105`), while
READY outputs are assigned in a rising-edge process alongside capture
(`internal/axi4_to_wishbone.sv:141-169`). This is evidence for the simple
module only. It does not apply to the separate AXI4-Lite opt-in adapters,
qualify a full AXI4 protocol, or establish any real-core behavior. No
production file was edited; P4-A remains Open.
