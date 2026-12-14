# P4-B current AHB-Lite and AXI4-Lite Single reset requalification

Four existing, focused selected generated-wrapper reset controls were
requalified at Wrapper `c32b54d`, after the selected AHB and AXI4-Lite
adapter changes. These controls are companion synthetic masters to the
eight P2-certified route types. They do not replace the pinned P2 source
programs or change their candidate bytes. All four rendered wrapper SHA-256
values matched the current P2-certified Single candidates before HDL ran.

| Route | Current wrapper SHA-256 | Executed result | Raw receipt SHA-256 |
| --- | --- | --- | --- |
| AHB-Lite SV | `97659c1090ea307a65ad613055aaf573b1a7a409f2a49ed9e47902a955c4e1cb` | One old write held for five sink samples, no old ACK after reset; one fresh byte write got one ACK with select `2`. Verilator test passed `1/1` in 5.14 s. | [Receipt](p4b-ahb-sv-reset-current-receipt-2026-12-14.json) `a02ecc24…` |
| AHB-Lite VHDL | `7463735b0d01269fe1ad9bc1a969002e94f902d2d70f87b31db50f882351f449` | Same old cancellation and fresh byte write. GHDL test passed `1/1` in 0.26 s. | [Receipt](p4b-ahb-vhdl-reset-current-receipt-2026-12-14.json) `4869778d…` |
| AXI4-Lite SV | `c459118c48047c088f15505f98c86791454350e8844704e0fc43d94207447caf` | One accepted AW/W, five held old WB samples, no old ACK or B after reset; fresh AR got one delayed ACK and R, with no unsolicited write. Verilator test passed `1/1` in 5.19 s. | [Receipt](p4b-lite-sv-reset-current-receipt-2026-12-14.json) `9aec4d38…` |
| AXI4-Lite VHDL | `c903f84e7825339a064591dbb92e410e229ba1a4885b573955903d11e4eeb908` | Same old cancellation and fresh read with one accepted response. GHDL test passed `1/1` in 0.35 s. | [Receipt](p4b-lite-vhdl-reset-current-receipt-2026-12-14.json) `649bcd4f…` |

The test source pins now refer to the current generator and adapters. The
AHB VHDL synthetic core's previous mixed reset process was rejected by
current selected-top GHDL synthesis because it inferred a latch for `epoch`.
It was changed to a rising-edge reset process; source observation and the
focused executable check then passed with the same generated wrapper SHA.
The AXI4-Lite VHDL companion imports the corrected rising-edge Simple AXI4
reset core. This is a fixture admission correction, not an adapter fix or a
new P2 source program. The older reset receipts remain historical at their
original source pins.

Every new raw receipt records source pins, core/config/wrapper/bench digests,
exact tool argv, return codes and output. The four focused checks include
12 GiB available-memory and 4 GiB scratch preflight; SV builds use
Verilator `-j 1`. `py_compile` and `git diff --check` passed. These are
one pending-write cancellation and one fresh request per selected language
route. Other reset timings and stale ACK identity from an untagged external
sink remain outside this evidence. P4-B remains Open pending the Simple
AXI4 companion requalification and the owner-approved route-level machine
review.
