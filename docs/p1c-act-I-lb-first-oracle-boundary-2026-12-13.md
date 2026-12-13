# First I-lb ACT oracle boundary

The adjacent `p1c-act-I-lb-00-subword-2026-12-13.json.gz` and
`.json.stdout.gz` preserve one source-pinned I-lb-00 compile/run. Both
commands returned zero in 15.974/0.046 seconds, peak child RSS 346608 KiB,
scratch 183219013 bytes. The validator found tohost 1, and the existing
accepted read/Sail/final-RAM replay plus 83/83 DATA/RVFI stores have no
first mismatch. The private load oracle returned `captured_nonpass` at load
index 234, RVFI order 984.

At that event the effective address and accepted DATA address are both
0x00008001, DATA byte select is 2, RVFI read mask is 1, and the accepted
response is 0xa448e18a. Its byte at offset 1 is 0xe1, so signed LB expects
0xffffffe1. The retired register and RVFI read-data record both contain
0xffffffe1. The first oracle mistakenly expected an aligned bus address and
a shifted RVFI mask. The raw receipt is retained as a checker failure; it
must be replayed after a source-only correction before any I-lb result is
promoted. No HDL rerun or other subword case was attempted.
