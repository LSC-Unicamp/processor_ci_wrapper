# P4-A VHDL AXI4-Lite held-response reset checkpoint, 2026-12-12

The focused fixture `tests/test_p4a_axi4lite_vhdl_held_response_reset.py` pins `internal/axi4lite_to_wishbone.vhd` at SHA-256 `5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b` before GHDL and after execution. It selects `DECOUPLED_WRITE_OPT_IN=true`. An independent Wishbone sink ACKs only after three stable falling-edge request samples. The bench has a 350 ns watchdog and the driver limits each GHDL command to 30 seconds.

The finite sequence completes a checked write, holds `BVALID` while `BREADY=0`, then asserts asynchronous reset after ACK. It checks that BVALID clears without a B handshake or another Wishbone request. After release, a distinct read completes, holds `RVALID` and `RDATA` while `RREADY=0`, and resets after ACK. It checks that the read response clears without an R handshake. A third, distinct write proves recovery. The VHDL write checks require AW/W capture before the later Wishbone launch edge; the read check requires AR acceptance and Wishbone launch on the same edge. The sink checks write address, data, mask and stability, and read address, direction and stability; it does not assume a fresh read `wb_sel_o`. Exact final counts are three requests, three ACKs, two AW, two W, one AR, one B and zero R handshakes. The B handshake belongs to the recovery write.

The single `python -m pytest -q -s tests/test_p4a_axi4lite_vhdl_held_response_reset.py` attempt passed with one GHDL analysis, one elaboration, and one short run finishing at 283 ns. There were no failed attempts or correction runs. Before launch, `MemAvailable` was 25,318,664 KiB and `/tmp` had 16,161,619,968 bytes free, above the 12 GiB and 4 GiB gates. The argv were:

- `/usr/bin/ghdl -a --std=08 /home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p4a-vhdl-held-response-reset/internal/axi4lite_to_wishbone.vhd /tmp/p4a_vhdl_held_response_reset_u79lnw42/tb_held_reset.vhd`
- `/usr/bin/ghdl -e --std=08 tb_held_reset`
- `/usr/bin/ghdl -r --std=08 tb_held_reset --assert-level=error --stop-time=350ns`

GNU time reported analysis elapsed 0.00 s and peak RSS 7,524 KiB, elaboration elapsed 0.01 s and peak RSS 8,984 KiB, and run elapsed 0.02 s and peak RSS 11,988 KiB. Scratch files totaled 13,086 bytes before isolated `/tmp` cleanup. The source SHA was unchanged after the run. Python syntax and `git diff --check` passed.

This finite synthetic check covers completed held responses. The accepted VHDL reset fixture covers pending-request cancellation separately. P4-A remains open; this checkpoint makes no general reset or production claim.
