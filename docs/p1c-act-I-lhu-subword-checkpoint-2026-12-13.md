# I-lhu source-bound result checkpoint

The immutable adjacent I-lhu report/raw SHA-256 pair is
`7cd88a92114b1b4cd9e7534f132ae1be720c98a2e2150617b4038f1a9fd0792d` /
`cd761673c35e0942a9f04002367505f63560f902c3fd27e92253f78b8d08d244`.
One Verilator compile/run returned zero in 15.659/0.045 seconds at 347336
KiB peak child RSS and 183218925 scratch bytes; source and resource
preflights passed. The validator found tohost 1.

Independent saved-log replay checked 323 accepted DATA reads against 323
RVFI records and unsigned register results: 123 LHU, 54 LBU and 146 LW
helper loads, with no first mismatch. All 76 DATA stores match RVFI
stores. All 1912 CORE and 399 DATA responses match initial image and
accepted prior writes. Final touched RAM and 53 printer bytes replay with
no mismatch. The separate 15140-word Sail signature matches, while its
preloaded bytes remain insufficient alone to prove execution.

This is one private I-lhu load result, not a public per-case or general
topology qualification. P1-C stays Open.
