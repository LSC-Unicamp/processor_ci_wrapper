# I-lh source-bound result checkpoint

The immutable adjacent I-lh report/raw SHA-256 pair is
`92576f362c497e10a285d629924281a6327811d8013e42dfa141d2bad1d4e688` /
`1f83e0617bce7d76acb366985745af242db8065ea997d5927be596a949d06350`.
One Verilator compile/run returned zero in 15.993/0.036 seconds at 347208
KiB peak child RSS and 183218983 scratch bytes; source and resource
preflights passed. The validator found tohost 1.

Independent saved-log replay checked 322 accepted DATA reads against 322
RVFI records and sign/zero-extended register results: 123 LH, 53 LBU and
146 LW helper loads, with no first mismatch. All 75 DATA stores match RVFI
stores. All 1905 CORE and 397 DATA responses match initial image and
accepted prior writes. Final touched RAM and 52 printer bytes replay with
no mismatch. The separate 15140-word Sail signature matches, while its
preloaded bytes remain insufficient alone to prove execution.

This is one private I-lh load result, not a public per-case or general
topology qualification. P1-C stays Open.
