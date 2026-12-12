# Current Wrapper source-pin requalification

This checkpoint follows the accepted private-source copy, selected SV dual
error/default, and VHDL feedback case correction. Only live test pins for
`main.py` (`2830592c`), `core/make_wrapper.py` (`c2657061`), and
`templates/wrapper_sv.j2` (`dcec0849`) were refreshed. Dependent hashes for
the SV dual active, same-address, write/read, error, opposite-error and
byte-lane test files were then recalculated in that order. Historical
receipts, saved traces, behavior oracles and production files were unchanged.
The public VHDL core opt-in suite's pins were integrated separately with its
feedback case correction.

The focused pure route and source checks passed 57 tests and 27 subtests.
One selected public SV dual write/read Verilator run passed in a private build
root using `-j 1`: generated wrapper SHA-256
`bf961c3a905fe954fe1f86cf7537473d5981dd0d90849e29cc9fa9599daba6ba`,
compile 4.95 seconds and 399772 KiB peak process RSS, run 0.00 seconds and
4056 KiB peak process RSS, and 949074 final scratch bytes. The independent
sink observed one write and one read with overlap. Other HDL fixtures were
not rerun here; this result does not expand P4-A protocol coverage.
