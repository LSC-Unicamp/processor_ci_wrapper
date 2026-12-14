# Public Vex Dual data continuation diagnostic

Foundation: accepted Wrapper `19c2a59`. This ticket added only a 21-cycle pre-edge trace to the existing pinned public store/load fixture and kept its fail-closed completion oracle. The public `build_wrapper` output still matched the accepted fixed candidate SHA-256 `af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`. The fixture checked the exact config, original Vex source and checkout, saved observation, renderer, endpoint, prior bench and tool pins before and after the run. No RTL, renderer or frozen gate file changed.

The trace records the first data sink ACK and the next 20 rising-edge samples: CPU dBus CYC/STB/WE/word address/CTI, Vex pending-command and cache-valid signals, `dBus_cmd_ready`, endpoint state, sink request/ACK counts, and writeback PC/instruction. The traced internal signals are directly declared in the pinned Vex source and endpoint. The generated bench was inspected before launch; SHA-256 was `57db5489aeca16e2262491fe14e8fe332ef5c9caa14f5168a5426797247cecb0`.

Preflight found `MemAvailable=14,503,468 KiB` and `/tmp` free `6,360,780,800` bytes, above the 12 GiB and 4 GiB launch gates. The sole focused command was:

```text
python -m pytest -q tests/test_p2a_vexriscv_public_data_roundtrip.py::test_pinned_public_vexriscv_store_load --basetemp=/tmp/wrapper-p2a-vex-data-diagnostic-run-19c2a59/pytest
```

It invoked one `/usr/bin/verilator --binary --timing -j 1 -Wno-fatal --top-module tb --Mdir /tmp/wrapper-p2a-vex-data-diagnostic-run-19c2a59/pytest/test_pinned_public_vexriscv_st0/obj` compile with, in order, the generated bench, public `VexRiscv.sv`, original Vex source, and corrected endpoint; then one `Vtb` run. Compilation passed. GNU Time measured 6.94 seconds wall and 399,428 KiB peak process RSS. The run root occupied 1,570,019 bytes. Exact argv and full compile/run outputs remain under `/tmp/wrapper-p2a-vex-data-diagnostic-run-19c2a59/pytest/test_pinned_public_vexriscv_st0/`. Raw simulator stdout SHA-256 is `da33dd27d3d77c25df0233fe29798ef53e6533684e5272339c4644bc4830dbd4`.

## First cause classification

The data sink presents its ACK at cycle 186 while the CPU is writing word `0x3c000400` (`0xf0001000` in bytes). At cycle 187, `dBus_cmd_ready=1` and the endpoint is in RESPONSE (state 3), so the store completes. At cycle 188, Vex keeps CYC/STB high and switches WE to zero for the load at the same address. Its `io_mem_cmd_rValid` remains one. The endpoint enters REARM (state 5), where the pinned RTL exits only when `!cpu_cyc_i || !cpu_stb_i`; neither condition occurs during the 20 following sampled cycles. No second sink request or ACK appears. The later 700-cycle watchdog repeats the original `d_req=1 d_ack=1 cpu_d=1 wb=0 exec=0 stored=0000002a` failure.

This is a concrete selected-route compatibility defect: the endpoint's CTI `000` rearm rule blocks an observed back-to-back Vex store then load with continuous CYC/STB. The trace does not determine a safe RTL correction by itself; the next slice must distinguish the accepted store response from a new command while retaining no-duplicate and late-response fencing. No data roundtrip, broader Wishbone support, public production selection or P2-A closure is claimed. No retry or RTL fix was made in this ticket.

## Raw 21-cycle trace

The following lines are copied byte-for-byte from the retained simulator stdout; `ep_state=5` is `REARM` in the pinned endpoint enum.

```text
DATA_TRACE cycle=186 since_ack=0 cpu_cyc=1 cpu_stb=1 cpu_we=1 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=1 dbus_ready=0 ep_state=2 sink_req=1 sink_ack=1 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=187 since_ack=1 cpu_cyc=1 cpu_stb=1 cpu_we=1 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=1 dbus_ready=1 ep_state=3 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=188 since_ack=2 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=189 since_ack=3 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=190 since_ack=4 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=191 since_ack=5 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=192 since_ack=6 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=193 since_ack=7 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=194 since_ack=8 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=195 since_ack=9 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=196 since_ack=10 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=197 since_ack=11 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=198 since_ack=12 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=199 since_ack=13 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=200 since_ack=14 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=201 since_ack=15 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=202 since_ack=16 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=203 since_ack=17 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=204 since_ack=18 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=205 since_ack=19 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
DATA_TRACE cycle=206 since_ack=20 cpu_cyc=1 cpu_stb=1 cpu_we=0 cpu_adr=3c000400 cpu_cti=000 io_rvalid=1 cache_valid=0 dbus_ready=0 ep_state=5 sink_req=1 sink_ack=0 sink_acks=1 pc=8000000c retire=0 inst=0000a183
```
