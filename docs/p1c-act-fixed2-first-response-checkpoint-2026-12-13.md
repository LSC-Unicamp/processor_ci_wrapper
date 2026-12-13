# Fixed2 first-response fault classification

The one source-pinned diagnostic Verilator build/run exited zero in
16.089/2.855 seconds. Its private observed top SHA-256 is
`aeae85fa4c01578a6204a6d3b2798639134064da3c354ec2ee2fc756421c9c8d`.
Preflight found 18,963,848 KiB available memory and 13,987,164,160 free
`/tmp` bytes; peak child RSS was 347,352 KiB and scratch occupied 183,274,626
bytes. The run did not reach tohost one, so its captured status is nonpass.
The attempted `simulation_cycles=160` override did not shorten the pinned
private C++ harness loop: it still reached its 2,000,000 half-cycle bound.
Only the first 48 clock ticks received extra OBI/trap instrumentation.

At tick 12 the CORE grant is high with address zero and read data
`0x0003b097`; at tick 13 the wrapper presents `instr_rvalid_q=1` with that
same word. At ticks 16/17 the grant and following response similarly carry
address four and `0x0bc08093`. The sampled fixed2 grant schedule has no
mismatch. RVFI order 2 nevertheless traps on AUIPC at PC zero with exception
cause 25 (`EXC_CAUSE_INSTR_INTEGRITY_FAULT`), then repeats the trap. No DATA
ACK, printer output or tohost completion follows.

Pinned CV32E40S has `SECURE=1`. Its instruction OBI checker flags a parity
error when grant equals grant-parity, and when response-valid equals its
parity bit. The selected historical wrapper connects `instr_gntpar_i(0)`
and `instr_rvalidpar_i(0)`. A zero grant during a wait therefore has the
wrong odd-parity bit. The zero-delay trace's continuously high grant masked
this defect. The source-grounded next control is a private wrapper copy
with grant and response-valid parity driven as complements on both CORE and
DATA, followed by one separately authorized fixed2 run. No RTL correction
or broader variable-latency qualification is claimed here.

The immutable compressed report SHA-256 is
`c6cf5c3584595f3c232ffd5392f1221963c86566d64cbcbd233eb8216b4ca848`;
the compressed raw stdout SHA-256 is
`9b95daac1c8a823c2e6ca81417857863fc7567cd662278752dd72f1dd17cef98`
(uncompressed SHA-256
`a3bb32a6c328f1170163363b5a6299c667a870b94710fa9922fe6c07a641ef30`).
The frozen checklist and P1-C/T07/T08 statuses are unchanged.
