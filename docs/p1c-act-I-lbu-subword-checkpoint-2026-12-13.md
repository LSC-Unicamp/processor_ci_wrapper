# I-lbu source-bound result checkpoint

The immutable adjacent I-lbu report SHA-256 is
`d8ba918fa230e9283905a5cc75b1369d717a4f55d2fa1924c408f2e4ea7d2b1e`;
raw stdout SHA-256 is
`ebdb2d9c0eb71e6aecedef3a1d7573e3276a1435654b78ff28f1a9bb23c9e442`.
The selected private observed top is SHA
`38a2cd91fda9f31d5d7ec7c8e795d8e1eae4479ce63202eccf13d7185543b856`.
The single Verilator compile/run returned zero in 16.017/0.041 seconds at
346896 KiB peak child RSS and 183219026 scratch bytes.

The validator found tohost 1. Independent source-only replay of the saved
raw log checked 335 accepted DATA reads against 335 RVFI load records and
register results: 181 LBU and 154 LW helper loads, with no first mismatch.
All 84 DATA writes match 84 RVFI stores, all 2004 CORE and 419 DATA read
responses match the initial image plus earlier accepted writes, final RAM
has no replay mismatch, and 53 printer bytes match accepted writes. The
15144-word Sail signature matches, but it was preloaded and is not the
standalone execution oracle. A separate pure sign/zero and lane mutation
suite passed before this run.

This qualifies one private I-lbu fixture-specific load result. It does not
cover LH/LHU, another core/topology, or the public per-case gate; P1-C stays
Open and the frozen checklist is unchanged.
