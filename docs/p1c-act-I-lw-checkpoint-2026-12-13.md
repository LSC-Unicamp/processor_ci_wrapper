# P1-C mapped ACT I-lw checkpoint — 2026-12-13

The selected repaired-C CV32E40S wrapper ran ACT4 `I-lw-00` under the
source-pinned 524,288-byte shared RAM and exact-base write-only printer map.
The unchanged seven-case manifest has SHA-256
`cc2946c3dfe992c40f3da996e5c83b5e26046c7d348a81f8c57ac5ab84807e91`;
it pins this package/image, core/wrapper, ACT producer and Sail reference
artifacts. Pure source and reference preflight passed before the one HDL job.

The exact command was `python scripts/p1c_cv32e40s_act_breadth.py --bench-root
/tmp/rv-bench-p1c-act-breadth --case I-lw-00 --output
docs/p1c-act-I-lw-00-corrected-map-2026-12-13.json.gz`. The
[parsed report](p1c-act-I-lw-00-corrected-map-2026-12-13.json.gz) is 40,620
bytes, SHA-256
`ad87ecf6659facf6dc2621317a9e96cb698bd752778497edb83b7e7ad8287c89`;
the [raw stdout](p1c-act-I-lw-00-corrected-map-2026-12-13.json.stdout.gz)
is 44,836 bytes, SHA-256
`1c4d36597e16d5ac90e9bd56ae7d7ac03ee79949a989b39d9da2c683e957a636`.
The report retains the exact Verilator build/run argv and output hashes.
There was one build and one run, both returning zero in 15.719 and 0.037
seconds; the outer command took 17.17 seconds at 346,648 KiB peak RSS. The
Wrapper heavy simulator slot was released immediately after this job.

The program completed with tohost one at half-cycle 4,096. The monitor
recorded 1,519 ordered RVFI retirements, 1,859 CORE and 387 DATA
request/ACK edges, including 316 DATA reads. Every sampled read response
equals the pre-write word reconstructed from the pinned initial image and
earlier accepted writes. The 71 DATA writes match 71 ordered RVFI retired
writes. All **15,140** 32-bit words over the independently generated Sail
signature range `0x0000BB10` up to but excluding `0x0001A7A0` match; the
replayed signature SHA-256 equals the pinned `.sig` SHA-256
`252d9a430a2e468370cae9f1ec7b336ad81c49b58f0fe581df409839be3af2f1`.
The final touched RAM set has 16 words and matches byte-mask replay with no
first mismatch. Nineteen writes reached RAM. The other 52 exact-base printer
writes produced contiguous `PRINTER_BYTE` indices 0–51 and a final count of
52; the emitted bytes match the ACK-edge low bytes. No invalid mapped access
or RAM word-zero alias was observed.

This is one bounded real-core I-lw/T04 component with an independent Sail
final-memory oracle and explicit response evidence. It does not prove every
load/store dependency or other declared core/topology, and does not close
T04, T01–T09, or P1-C. No production wrapper or frozen checklist/criterion
was changed.
