# Simple VHDL AXI4 first-request timing

This bounded P4-A probe pairs with the SV result in `af60523`. It uses the current `internal/axi4_to_wishbone.vhd` at SHA-256 `37c717153d5e495ee708a3c8a570c5400ee34a9c19b9c786fdfe6047a313d28e`. The test pins the file before and after execution and does not edit the adapter.

`python3 -m pytest -q tests/test_p4a_simple_axi4_vhdl_handshake_order.py` passed (1 test). The test used one GHDL VHDL-2008 analysis, one elaboration, and two runs, selected with `READ_CASE=false` and `READ_CASE=true`; each run was bounded by a 100 ns watchdog and `--stop-time=100ns`. There were no failed compile or run attempts in this check.

The monitor counts AXI VALID and READY together at each rising edge, before the adapter's registered READY update. An independent WB sink checks the first request at the following falling edge, verifies its address and write fields, then supplies ACK after two stable request samples.

| Run | First WB request | Sampled AXI handshakes at that request | Later result |
| --- | --- | --- | --- |
| Write, simultaneous AW/W VALID | `WE=1`, address `0x1000`, data `0xA1B2C3D4`, select `1101` | AW=0, W=0 | AW=1 and W=1 at the next rising edge; one ACK and BID 5 response |
| Read, AR VALID | `WE=0`, address `0x2000` | AR=0 | AR=1 at the next rising edge; one ACK and RID 3 / `0xC0FFEE12` response |

The first WB request therefore precedes the corresponding sampled AXI handshake in both selected cases. ACK and response completion do not correct that ordering. This is a negative timing observation for the simple adapter, not a supported full AXI4 profile. Bursts, error mapping, other widths, production selection, and P4-A closure remain open.
