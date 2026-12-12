# P4-A pending-WRITE reset edge check — 2026-12-12

This is one CPU-independent reset case for the opt-in `ahb_to_wishbone` adapter at clean base `4849af283a9c70603e4b8da18c67dd8e414c75e0`, following the accepted pending-READ reset evidence `5db6a65`. The tested `internal/ahblite_to_wishbone.sv` SHA-256 is `3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d`, asserted by the test. The instance enables `HOLD_SINGLE_REQUEST=1` and `REQUIRE_VALID_HTRANS=1`; this does not select them in production.

One Verilator build and one short simulation run were used. The exact effective process argument vectors were:

```text
['/usr/bin/verilator', '--binary', '--timing', '--top-module', 'tb', '--Wno-fatal', '--Mdir', '/tmp/p4a_ahb_reset_write_vbcryzhl/obj', '/tmp/p4a_ahb_reset_write_vbcryzhl/tb.sv', '/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p1a-ahb-pending-write-reset/internal/ahblite_to_wishbone.sv']
['/tmp/p4a_ahb_reset_write_vbcryzhl/obj/Vtb']
```

The test creates the temporary bench and object directory with a fresh suffix on future runs. The compile timeout was 120 seconds and the run timeout was 10 seconds.

| Phase | Independent Wishbone and AHB observation |
| --- | --- |
| Edge 1–2, first NONSEQ SINGLE word write | `wb_cyc/stb/we=1/1/1`, address `0x1084`, strobe `0xf`, no ACK, `HREADYOUT=0`; data phase presents `0xd3a5c719` after address-phase sentinel `0x11223344`. |
| Asynchronous reset before edge 3 | Request clears immediately (`wb_cyc/stb=0/0`), `HREADYOUT=0`, sink acceptance count remains zero. |
| Edge 3 reset held with late ACK; edge 4 release with ACK still high and `HTRANS=IDLE`, `HWRITE=1`; edge 5 quiet IDLE | No Wishbone request or sink acceptance and no internal completion pulse. `HREADYOUT=1` after release denotes idle readiness, not write completion. |
| Edge 6–7, second NONSEQ write | Held request at `0x10c8`, strobe `0xf`, data-phase payload `0x9b42e6a1` after sentinel `0x55667788`, no ACK and `HREADYOUT=0`. |
| Edge 8 ACK, edge 9 quiet IDLE | Exactly one sink acceptance: edge 8, `0x10c8`, `0x9b42e6a1`, strobe `0xf`; request clears and `HREADYOUT=1`. Internal completion pulses at edge 8 only. |

The sink counts a write only when `HRESETn && wb_cyc && wb_stb && wb_we && wb_ack` at a rising edge, and records address, data, and strobe. The test asserts that count stays zero through reset and late ACK, then becomes and remains one. It also checks Wishbone request pins, ACK timing, `HREADYOUT`, and `HRESP=OKAY` separately; `dut.ready` is supplemental evidence. The observed post-edge completion vector at edges 0–9 is `0,0,0,0,0,0,0,0,1,0`.

Validation: `python3 -m pytest -q -s tests/test_p4a_ahb_reset_pending_write.py` passed one test. `python3 -m py_compile tests/test_p4a_ahb_reset_pending_write.py` and `git diff --check` passed. No broad suite was run. This bounded result does not resolve user F03x deferral or establish ISA support, full AHB behavior, production selection, P1-A/P4-A closure, or CFG-02 equality.
