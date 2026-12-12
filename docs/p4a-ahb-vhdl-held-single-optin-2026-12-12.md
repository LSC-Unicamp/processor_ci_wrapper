# VHDL AHB SINGLE held-request option

The prior pinned VHDL SINGLE probe `b9beeb9` observed `wb_cyc/stb` withdrawn after one ACK-free slave sample in both read and write runs. This change adds default-off `HOLD_SINGLE_REQUEST : boolean := false` to `internal/ahblite_to_wishbone.vhd`, mirroring the accepted SV SINGLE option. While a nonburst request is active and `wb_ack=0`, the enabled path retains CYC/STB at a rising edge. The default retains the earlier withdrawal behavior; burst handling is unchanged.

Source SHA-256 before this change was `12c7ffdd8a122e225d00e0ddf9d0ffd9ff142298768e33b4d1618c9727b14c73`; edited SHA-256 is `43bbd04ea8c7b425712cfddd7c3b207805d5e2bc708bc30472d3aaebc0e3b09f`. The focused `python3 -m pytest -q tests/test_p4a_ahb_vhdl_stalled_single.py` passed: one GHDL VHDL-2008 analysis, one elaboration, and four bounded read/write runs selected with the two booleans. There were no failed attempts in this increment. The test pins the edited source before and after execution.

| Selected path | Read and write result |
| --- | --- |
| Default | The independent two-sample slave sees one request sample, then CYC/STB withdraw. It sends no ACK, and no completion follows in the bounded window. |
| `HOLD_SINGLE_REQUEST=true` | The slave sees two stable request samples, ACKs once, then CYC/STB clear with one completion. The read captures `0xC0FFEE12`; the write presents address `0x1040`, full-word select, and data `0xA1B2C3D4`. No extra request or ACK appears in two further cycles. |

This establishes one selected SINGLE delay profile and preserves the old default. It does not prove indefinite no-ACK hold, changing write data under stall, reset, burst behavior, generic AHB qualification, production option selection, CFG-02 equality or P4-A closure.
