# Phase 6 NEORV32 VHDL wiring matrix checkpoint

This adds a second pinned real core and a second HDL to the Phase 6 corpus. It
uses the accepted NEORV32 five-word, dual-request Custom/native profile and
the existing directed ACK oracle. The good wrapper is the exact previously
qualified VHDL fixture. Each mutant changes one assignment in a private copy;
the core, source set, instruction/data images, GHDL binary, harness and
expected operations stay the same. Historical receipts remain untouched.

```sh
python3 -m scripts.p6_neorv32_wiring_matrix \
  --run-root /tmp/wrapper-p6-neorv32-20261215-run2 \
  --output /tmp/wrapper-p6-neorv32-20261215-report2.json
```

The command exited 0. The [full matrix receipt](evidence/phase6/neorv32_wiring/matrix.json)
has SHA-256 `68c11a54fbe584b70e65c4c01005a17e1579a50a906599b3ec59c23d2b1370b8`
and portable job key `ea64f94e2c317acee000300878f817610a036f7bd91a7a87bbc1b48a2b38db60`.
The receipt pins checkout `352535060d629fe2d268020e85b7959b83774581`,
all 20 ordered CPU sources, config, original wrapper, GHDL binary, current
validator/oracle, exact four-stage argv, both images and candidate hashes.
The images retain SHA-256 `62fbdddc...` and `3c1e6eca...` from the accepted
directed job. The [good ACK report](p1d-neorv32-directed-five-word-2026-12-13.txt)
is byte-identical to the prior immutable artifact, SHA-256 `c72a3d8f...`.

| Candidate | Wiring change | GHDL stages | Runtime result | Trusted ACK comparison | First mismatch |
| --- | --- | --- | --- | --- | --- |
| good | None | `0/0/0/0` | directed pass | pass, three exact events and completion | none |
| returned_bit | Flip bit 0 in `dbus_rsp_data` sent to the CPU | `0/0/0/1` | signature timeout | fail, three events | event 1 write data: `5 → 4` |
| write_bit | Flip bit 0 in external `data_mem_data_out` | `0/0/0/1` | signature timeout | fail, three events | event 0 read-cycle driven data: `0 → 1` |

The three normalized command sequences are equal. All source analysis,
harness analysis and elaboration stages passed. The mutation runs reached the
same three ACK events, then the harness rejected the missing final signature
at 20,005 ns. The production validator therefore reports `runtime_error`
before it parses the trusted ACK file; the matrix independently parses that
file with the already accepted `compare_vhdl_ack` oracle and records the exact
first mismatch. The [raw GHDL output and mutant ACK files](evidence/phase6/neorv32_wiring/)
are retained beside the receipt. Peak child RSS was 48,160 KiB for good and
returned-bit, 48,376 KiB for write-bit; individual case scratch ranged from
76,538 to 1,394,004 bytes.

This establishes detection of **two of two selected VHDL wiring faults**. It
does not establish general fault coverage or classify the cause of arbitrary
GHDL failures. In particular, the validator's early runtime-error return
still limits production first-mismatch attribution. Phase 6 and M4 remain
open for the representative corpus scope, CI tiers and promotion policy.
