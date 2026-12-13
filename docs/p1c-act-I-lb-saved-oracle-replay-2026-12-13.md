# Source-only replay of the pinned I-lb result

The immutable first I-lb report SHA-256 is
`d4d61986836a19f0e960079567041ac14a317531120bff0fe3ef4e602247f222`;
the raw stdout SHA-256 is
`589a25d0c25eaf1fa955a844e93da8374da6fa3d6b4facf3b386f7bccd56e031`.
Its saved `captured_nonpass` status remains unchanged. The only first
mismatch was the private oracle's aligned-address/shifted-RVFI-mask
assumption at RVFI order 984. The corrected source-only oracle uses the
effective byte address for both RVFI and accepted DATA, the unshifted
RVFI mask, and the lane-shifted DATA select, as shown by the pinned core's
RVFI and selected wrapper signals.

Replaying the same raw rows checks **334/334** nontrapping retired loads,
accepted DATA reads and RVFI load records with no first result mismatch:
127 LB, 53 LBU and 154 LW helper loads. The accepted response byte at the
first formerly failing event is 0xe1 and the retired signed value is
0xffffffe1. All 83 accepted DATA writes match 83 RVFI stores; 1997 CORE
and 417 DATA accepted responses match the pinned initial image plus
earlier writes, final touched RAM words match, and all 52 printer bytes
match their accepted writes. The separate 15144-word Sail comparison has
no mismatch but its preloaded signature alone is not execution proof.
The validator had already observed tohost 1 in the original run.

One saved positive replay and pure lane/mask/result mutation controls pass
without another HDL compile or simulation. This admits one fixture-specific
I-lb execution result under the corrected oracle, while the historical
report's recorded status remains `captured_nonpass`. LBU/LH/LHU packages
and public per-test qualification remain unrun; P1-C is Open.
