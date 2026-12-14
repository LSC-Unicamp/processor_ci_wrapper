# VexRiscv continuing-ERR endpoint correction

Foundation: accepted Wrapper `c961b59`. The pinned VexRiscv source SHA-256 is
`465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f`.
Its instruction burst index advances on either ACK or ERR at `VexRiscv.v:4663-4666`,
while CYC/STB remain asserted for a nonzero burst index at `:4377-4391`.
The earlier endpoint entered `REARM` after a sink ERR on CTI `010`, waiting
for CYC/STB to fall and blocking the next Vex beat.

The endpoint now records whether a response came from a launched sink beat.
After either sink ACK or ERR on CTI `010`, it enters `BURST_NEXT` and admits
only the next sequential word beat. A local invalid-control ERR has no
launched beat and still enters `REARM`. The directed instruction-side check
holds CYC/STB high through a CTI `010` sink ERR at word address `0x120`,
then checks a new request at byte address `0x484` and a terminal CTI `111`
ACK. The earlier invalid BTE/CTI, delayed responses, read-only zero data,
address extreme and reset-drain controls remain in the same focused bench.

Preflight found 15,037,472 KiB MemAvailable and 6,935,285,760 bytes free
in `/tmp`. One isolated focused pytest invocation performed one Verilator
`-j 1` compile and one short run:

```text
python -m pytest -q --tb=short --basetemp=/tmp/p2a-vex-continuing-err-run-20261214/pytest tests/test_p2a_vexriscv_wb_word30_endpoint.py
1 passed in 5.45s
VEX_WB_WORD30_PASS ro_req=5 ro_ack=4 ro_err=2 rw_req=2 rw_ack=1 rw_err=2
```

The pass marker is asserted by the test from simulator output. Outer elapsed
time was 5.73 seconds, maximum process RSS 399,216 KiB, and the isolated
root occupied 1,184,179 bytes. Corrected endpoint SHA-256 is
`d9fab606790b222f9716f1dfbf431799cfeebe604292a9c2715199f986c01a12`;
focused test SHA-256 is
`149d49de039b6879dfa6bfa6ca7bc639a7b144caca2a9634d88c015396c7647d`.
Python syntax and staged diff checks passed.

This is one standalone endpoint check. It does not connect the real Vex top,
prove same-address back-to-back rearming, establish sink quiescence, or admit
a public renderer. P2-A/P2-B and the frozen checklist remain unchanged.
