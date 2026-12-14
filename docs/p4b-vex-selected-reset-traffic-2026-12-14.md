# Selected Vex Dual reset during an instruction request

This is one P4-B machine-behavior check for the unchanged public VexRiscv
Wishbone Dual SIMULATION route. It uses the pinned Vex source, config,
Verilator, current word-to-byte endpoint and the exact generated wrapper
candidate SHA-256 `af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`.
The test derives only the common port wiring from the accepted public
`core/fixtures/vexriscv_dual_store_load_tb.sv` pin
`39339a89a91eb5be0d5499372a08587cf8519e70d01c50e0c4348eb78af0abe2`;
its independent sink and stimulus are a separate bounded fixture. The
generated wrapper bytes matched the current P2 candidate before compilation.

One instruction request at byte address `0x80000000` was observed without an
ACK. Reset then canceled its CPU-facing CYC/STB and ACK/ERR. The unreset sink
returned the old ACK after reset release while asserting nonquiescence; no
CPU-facing ACK/ERR or new downstream request was attributed to it. After the
sink released ACK and attested quiescence, a new instruction request at the
same address held for two ticks, then completed once with the independent
sink's NOP word. The final marker was
`VEX_SELECTED_RESET_TRAFFIC_PASS canceled=1 late_ack_drained=1 fresh_ack=1`.
This proves one pending instruction-read cancellation and late-ACK drain on
the selected source/candidate/endpoint. It does not prove data-side reset,
memory retention, byte order or arbitrary reset timing.

Three serial focused invocations were made in isolated `/tmp/p4b-vex-selected-reset-traffic-*`
roots with one Verilator `--binary --timing -j 1` compile and one short run each.
The first reduced bench used a 100-tick first-fetch watchdog and stopped at
`tb.sv:110` before any request. The accepted pinned first-fetch bench allows
500 ticks; changing only that watchdog let the second run reach and pass the
reset and late-ACK checks, but its 100-tick *post-reset* watchdog stopped at
`tb.sv:140` before the restarted CPU fetched. A final watchdog-only correction
to 500/500 passed: `python3 -m pytest -q -s
tests/test_p4b_vex_selected_reset_traffic.py
--basetemp=/tmp/p4b-vex-selected-reset-traffic-retry2` returned `1 passed in
6.55s`. The two earlier failures remain harness-timeout evidence, not
RTL defect classifications. The passing emitted bench was 5,748 bytes,
SHA-256 `c97d2e0c945126f20a0174ab41c6227f033a3f7c6c83da56c4bb2ec54aa6ba99`;
its saved `run.stdout` was 361 bytes, SHA-256
`a752fa9c769e77ab5e0b33d0d3f1e0c43984470c2674040bd66da6e2bd572e73`.
No production RTL or P2 selection changed.

This check contributes to frozen P4-B clause 2 at one selected reset schedule.
P4-B remains Open for the other selected routes and Vex external byte order;
the frozen checklist and eight-route support decision are unchanged.
