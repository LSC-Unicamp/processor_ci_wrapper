# P4-A VHDL AXI4-Lite mixed arrival, 2026-12-12

This selected opt-in fixture pins `internal/axi4lite_to_wishbone.vhd` to SHA-256 `5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b` and sets `DECOUPLED_WRITE_OPT_IN=true`. The pin matched before and after the run. It uses a synthetic 32-bit AXI4-Lite master and an independent Wishbone sink. Each ACK follows three falling-edge samples of stable request fields. The VHDL implementation captures AW/W on one rising edge and launches the corresponding WB write on the next. It leaves `wb_sel_o` unchanged for a read, so the fixture checks read address and direction without requiring a new read select value.

The first write uses address `0x1040`, data `0x12345678`, and mask `0xB`. Its B response remains held while the master offers a distinct read of `0x2084`. The read cannot handshake or launch until B consumption. Its independent delayed ACK returns `0xA1B2C3D4`; its R response remains held while the master offers a second write of address `0x30C8`, data `0xC0FFEE12`, and mask `0x5`. Neither AW nor W can handshake or launch until R consumption. The fixture then completes the second write and consumes its B response. It checks exact AW=2, W=2, AR=1, B=2, R=1 handshakes and WB requests=3, ACKs=3; write addresses, data, and masks; stable WB fields through each delayed ACK; both OKAY B responses; read data and OKAY R response; and no early or duplicate request or response.

One GHDL analysis, elaboration, and short run passed on the first attempt. There was no correction rerun. The launch gate observed `MemAvailable=26400576 KiB` and `/tmp` free `16161939456` bytes, above the 12 GiB and 4 GiB thresholds. The isolated scratch directory was `/tmp/p4a_axi4lite_vhdl_mixed_onpm6686`. Commands below were wrapped by `/usr/bin/time -f peak_rss_kib=%M`.

| Step | Effective argv | Elapsed | Peak process RSS | Scratch bytes after step | Result |
| --- | --- | ---: | ---: | ---: | --- |
| Analysis | `/usr/bin/ghdl -a --std=08 <workspace>/internal/axi4lite_to_wishbone.vhd /tmp/p4a_axi4lite_vhdl_mixed_onpm6686/tb_mixed_arrival.vhd` | 0.006 s | 7340 KiB | 10611 | Passed |
| Elaboration | `/usr/bin/ghdl -e --std=08 tb_mixed_arrival` | 0.013 s | 8576 KiB | 10611 | Passed |
| Run | `/usr/bin/ghdl -r --std=08 tb_mixed_arrival --assert-level=error --stop-time=400ns` | 0.026 s | 11684 KiB | 10611 | Passed at 311 ns |

`<workspace>` is `/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p4a-vhdl-mixed-arrival`. Focused `python -m pytest -q -s tests/test_p4a_axi4lite_vhdl_mixed_arrival.py` passed (`1 passed`). Python syntax compilation and `git diff --check` passed.

This is one finite write-read-write serialization profile for the selected VHDL opt-in adapter. P4-A remains open. It establishes no general fairness, production selection, or full AXI4-Lite qualification claim.
