# P1-C completed wrong final-state candidate 1

The private high-address returned-data lane variant leaves data reads with
address bit 16 clear unchanged and exchanges 16-bit halves when bit 16 is
set. It is derived from the pinned repaired-C CV32E40S wrapper by one source
replacement, SHA-256
`fe7887ba74e5045b17b22c86830d798218bf01f19d2a57141d849a11dc9ff754`.
It is a diagnostic variant, not a production wrapper edit.

The first global-swap diagnostic corrupted startup pointer load `0x00008340`
and did not complete. This variant leaves that load untouched and changes the
first ACT operand read at `0x00010FB0`. On the same pinned ACT4 `I-addi-00`
image and RVFI harness as the repaired-C reference, one Verilator compile
and run completed. The first differing observed retirement is order 215,
PC `0x000414E0`, instruction `0x00012203`: x4 was `0xA3096F5C` versus the
reference `0x6F5CA309`. The first accepted-bus sequence difference is index
7: mutant write `0x0000F238` at half-cycle 476 versus reference read
`0x000083B0` at 514. The mutant retired a full-mask tohost store of
`0x00000003` at order 3003; the final stored tohost word is 3. The passing
reference retired tohost 1. The validator correctly reported
`signature_missing` because its pass oracle expects 1. The ACT completion is
a wrong final result, not a timeout. The mutant had 3,004 retirements and
791 accepted-bus rows.

The exact private ACT command was
`python scripts/p1c_cv32e40s_high_region_lane.py --bench-root /tmp/p1c-rvbench-pinned-1213 --tools-root /home/gabcro/Code/Processor_CI/RV-Bench/tools/wrappers --report /tmp/p1c-cv32-high-region-1213.json`. The run used the script versions at evidence commit `b10f1fd`.
The pinned source/core/image identities are in the
[complete report](p1c-cv32-high-region-diagnostic-2026-12-13.json.gz)
(SHA-256 `ed19aea41015ef828738a5f141f277c49511d26ec75951fde503a5ea5cf4e23a`).
The [raw stdout](p1c-cv32-high-region-diagnostic-2026-12-13.stdout.gz)
has SHA-256 `46e19efa3ee0a1ac944cf876388516d9897023f79719455047da59e67e048708`.
Compile/run took 15.686/0.046 s with 120 s caps. Launch MemAvailable was
19,938,044 KiB, `/tmp` free 14,722,248,704 bytes, cumulative child
high-water RSS 347,016 KiB, and scratch 183,019,672 bytes.

The **same exact mutant** independently passed the historical eight-word
ADDI→SW signature smoke on the original two-memory harness: expected write
`0x3C=5`, validator `pass/runtime`. Its [saved report](p1c-cv32-high-region-signature-smoke-2026-12-13.json)
has SHA-256 `a3f1dc4f3c14b8a18bedf879799734d1e41db0f684290df5344e9a6cdd93ccba`.
Compile/run took 13.699/0.014 s; launch MemAvailable was 19,857,452 KiB,
`/tmp` free 14,710,362,112 bytes, cumulative child RSS 356,196 KiB, and
scratch 186,716,996 bytes. The old signature monitor reports request-level
writes repeatedly until its bound; it does not prove a one-response bus
transaction.

This is one candidate under the frozen two-case interpretation. Its exact
real-core accepted/response reconciliation is still missing; the private
ACT monitor records accepted bus requests and RVFI, but does not count every
response. A second distinct wrapper mechanism with its own old-signature
pass, first architectural divergence and completed wrong final state is also
required. T01–T09 workload breadth remains separate. P1-C stays Open, and
the frozen checklist and criteria are unchanged.
