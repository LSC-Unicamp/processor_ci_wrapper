# P4-A bounded AHB SINGLE handshake observation — 2026-12-10

## Scope and pin

This is a CPU-independent observation of the existing `internal/ahblite_to_wishbone.sv`, not a general AHB compatibility claim or a production fix. Adapter SHA-256: `1ed625a66972a185f62b0150b4fbcce1cab4a44918f085580683e59a965e039d`. The focused test checks this pin before simulation. Local Verilator: `Verilator 5.054 2026-11-01 rev v5.054`.

The test generates one tiny SystemVerilog bench and compiles it once per invocation. Effective compile argv, with `T` denoting the unique temporary directory made by `tempfile.TemporaryDirectory(prefix="p4a_ahb_single_")`, is:

```text
/usr/bin/verilator --binary --timing --top-module tb --Wno-fatal --Mdir T/obj T/tb.sv /home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p4a-ahb-single-handshake/internal/ahblite_to_wishbone.sv
```

The two bounded executable argv are `T/obj/Vtb +MODE=0` (read) and `T/obj/Vtb +MODE=1` (write). `T` is replaced with its actual absolute temporary path at execution. Each executable exits after six rising edges; the test has a 10-second timeout per run and a 120-second compile timeout.

## Edge oracle and stimulus

Each run resets at edge 0, accepts one aligned 32-bit NONSEQ SINGLE transfer at edge 1, changes the master to IDLE with `HREADY=0`, waits without ACK at edges 2 and 3, supplies a diagnostic ACK at edge 4, and samples one more edge. The master holds address, write direction, size and write data. The diagnostic responder deliberately returns the latched transaction's ACK and read value even when the adapter drops `wb_cyc/stb`; its completion observation does **not** establish interoperability with a protocol-compliant slave.

Values below are sampled one time unit after each rising edge, after nonblocking assignments settle. The independent request rule requires `wb_cyc=wb_stb=1` at acceptance and at both unacknowledged wait edges, with stable `wb_adr`, `wb_we`, and `wb_wstrb`. `HREADYOUT` must remain low while waiting, then rise with completion and the read value. The write run additionally requires stable `wb_dat_w`.

| Run | Edge | `wb_cyc/stb` | `wb_adr` | `wb_we/strb` | `wb_ack` | `HREADYOUT` | `HRDATA` |
| --- | ---: | --- | --- | --- | ---: | ---: | --- |
| Read | 1 accept | 1/1 | 00001040 | 0/f | 0 | 0 | 00000000 |
| Read | 2 wait | **0/0** | 00001040 | 0/f | 0 | 0 | 00000000 |
| Read | 3 wait | **0/0** | 00001040 | 0/f | 0 | 0 | 00000000 |
| Read | 4 ACK | 0/0 | 00001040 | 0/f | 1 | 1 | a5c31d72 |
| Write | 1 accept | 1/1 | 00001084 | 1/f | 0 | 0 | 00000000 |
| Write | 2 wait | **0/0** | 00001084 | 1/f | 0 | 0 | 00000000 |
| Write | 3 wait | **0/0** | 00001084 | 1/f | 0 | 0 | 00000000 |
| Write | 4 ACK | 0/0 | 00001084 | 1/f | 1 | 1 | a5c31d72 |

The write data was `63b4e219` at acceptance and both wait edges. At edge 5, `HREADYOUT=1` and `HRDATA=a5c31d72` in both runs. The held-request oracle fails at edges 2 and 3 in both runs. The focused test asserts the observed classification `held_request_violation`; a passing pytest result means the defect was reproduced, not that the adapter supports this handshake. The source's clocked default deassertion is therefore confirmed dynamically for these two bounded transfers.

No no-ACK case was used: the two allowed runs characterize one delayed read and one delayed write. No CPU ISA behavior, broader AHB semantics, CFG-02 evidence, or P4-A closure is inferred.

## Verification

`python -m pytest -q -s tests/test_p4a_ahb_single_handshake.py`: 1 passed; both six-edge traces were emitted. `python -m py_compile tests/test_p4a_ahb_single_handshake.py` and `git diff --check` were also run.
