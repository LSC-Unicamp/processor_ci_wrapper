# T02x registered response checkpoint — 2026-12-12

Foundation `6dfdcbb`. The focused test reuses the selected T02x job, seven pinned original core sources, authored patch, 7,091-byte wrapper (`66c7486db2f724b11fdbab73d97f360122a9850c809b58876ebd832b20a3b906`), and instruction image (`5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec`) from [the accepted first-transaction checkpoint](p2b-t02x-first-transaction-checkpoint-2026-12-12.md). The test checks those source hashes before build. The test-only copy of `verification_tb.vhd` defers its signature stop until cycle 19 so the first data ACK can be observed inside the core; its SHA-256 is `d4079d6735e23a25966b5937ac4cb024e6a26adf94af23bbf5916c6860c56a86`. The patched pipeline's `instr_rvalid_i`-guarded `instr_word_ID_lat` assignment is checked before GHDL. Production bytes are unchanged.

The first focused GHDL test ran after resource preflight, but its tool output was truncated during session compaction and the temporary root was removed. It is evidence-limited. One coordinator-authorized rerun of the **same** test and oracle saved the output and `/usr/bin/time` record outside the temporary root. Its preflight had MemAvailable 24,212,332 KiB and `/tmp` free 15,617,304 KiB. GHDL 6.0.0 analysis, elaboration, and run all returned zero; the single focused pytest passed in 0.20 s. Enclosing peak RSS was 47,280 KiB, wall time 0.48 s, and private scratch reached 144,691 bytes. Raw output was saved locally at `/tmp/t02x-response-rerun-pytest.txt`; that path is ephemeral.

The exact rerun argv was:

```text
ghdl -i --std=08 --work=work --workdir=/tmp/p2b-t02x-response-v2ko1bq_/build -P/tmp/p2b-t02x-response-v2ko1bq_/build /var/tmp/wrapper-source-b3avttt2/source/klessydra-t0-2th/PKG_RiscV_Klessydra_thread_parameters.vhd /var/tmp/wrapper-source-b3avttt2/source/klessydra-t0-2th/PKG_RiscV_Klessydra.vhd /var/tmp/wrapper-source-b3avttt2/source/klessydra-t0-2th/STR-Klessydra_top.vhd /var/tmp/wrapper-source-b3avttt2/source/klessydra-t0-2th/RTL-Processing_Pipeline.vhd /var/tmp/wrapper-source-b3avttt2/source/klessydra-t0-2th/RTL-Program_Counter_unit.vhd /var/tmp/wrapper-source-b3avttt2/source/klessydra-t0-2th/RTL-CSR_Unit.vhd /var/tmp/wrapper-source-b3avttt2/source/klessydra-t0-2th/RTL-Debug_Unit.vhd /tmp/p2b-t02x-response-v2ko1bq_/.wrapper-candidate-dyp91rr7/T02x.vhd /tmp/p2b-t02x-response-v2ko1bq_/internal/memory.vhd /tmp/p2b-t02x-response-v2ko1bq_/build/verification_top.vhd /tmp/p2b-t02x-response-v2ko1bq_/build/verification_tb.vhd
ghdl -m --std=08 --work=work --workdir=/tmp/p2b-t02x-response-v2ko1bq_/build -P/tmp/p2b-t02x-response-v2ko1bq_/build verification_tb
ghdl -r --std=08 --work=work --workdir=/tmp/p2b-t02x-response-v2ko1bq_/build -P/tmp/p2b-t02x-response-v2ko1bq_/build verification_tb --vcd=/tmp/p2b-t02x-response-v2ko1bq_/build/build/top.vcd
```

The independent VCD oracle requires unique source-bound internal paths and a 1 fs timescale. It samples bus ACK immediately before each rising edge and the core state after all changes at that edge. Its first-failure result was null:

| Edge | Checked core-side observation |
| --- | --- |
| 25 ns instruction ACK | `u_processor.instr_rvalid_i=1`, `instr_rdata_i=0x00500593` |
| 35 ns | patched `pipe.instr_word_id_lat=0x00500593` |
| 55 ns | `u_processor.pc_if=4` after the first fetched word |
| 155 ns data write ACK | `u_processor.data_rvalid_i=1`, `data_rdata_i=0` |

The rerun VCD SHA-256 was `d0ecbbaa05fa40d6460bb238e5d3215b195bfc4a0572e23bcee810a63d0fdc28`. The stock validator still returned `pass/signature`, `smoke_only=true`; the test-only monitor emitted `T02X_RESPONSE_WINDOW_DONE` after the response window. The 35 ns registered instruction word and 55 ns PC progression support one CPU-side instruction-consumption observation. The data transaction is a write, so its valid/data signals prove delivery to the core input, **not** consumption of a load result. This finite trace does not qualify ISA execution, general response timing, other T02x jobs, or P2-B closure.
