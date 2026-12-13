# P1-D same-profile strict SV/VHDL four-event comparison

The [bounded runner](../scripts/p1d_strict_cross_backend_directed.py) reused
the accepted synthetic 32-bit classic four-event workload, independent
expected events and two fixture sources. Its [raw report](p1d-strict-cross-backend-directed-2026-12-13.json)
is SHA-256 `d3ad160d21ad36a2aa0ba5faf6e0a2d5a9dc8e5e62567bfbfb331e071394161b`.
It pins twelve fixture, memory, harness and adapter source hashes, both tool
binaries, effective command arguments and raw command output. The source/tool
preflight passed before and after the runs. Each backend used its own
temporary build root and passed the 12 GiB MemAvailable/4 GiB `/tmp` gate.

One strict Verilator compile and run passed at `directed` with four accepted
and four response events, one completion, no first mismatch and no smoke-only
promotion. Its compile argv used `-Wall` and exactly five reviewed
fixture-specific warning classes: `DECLFILENAME`, `GENUNNAMED`, `WIDTHEXPAND`,
`UNUSEDSIGNAL` and `CASEINCOMPLETE`. The same selected fixture/memory warning
reasons are documented by the earlier assertion-sentinel check in
`tests/test_regression_fixtures.py`; this report records them per run in
`strict_warning_waivers`. The argv contains neither `--no-assert`,
`--bbox-unsup` nor `-Wno-fatal`. It added no source macro. The SV run took
5.010 seconds end to end.

One strict GHDL `--std=08` default-library analysis, elaboration and run
passed at `directed` with the same four accepted and four response values,
one signature, one completion and no first mismatch. The runtime argv
contains `--assert-level=error`. Its run took 0.071 seconds end to end.
The receipt's `ru_maxrss=346884 KiB` is cumulative child-process peak across
the two sequential jobs, not an isolated process maximum.

Both observed the ordered write `0xA1B2C3D4` at byte address `0x20`, read the
same value there, write signature `5` at `0x3C`, and write terminal
`0xC0DEF00D` at `0xFC`. Normalized write/read direction, address, write data
and response data matched at every index. SV accepted at cycles
12/14/16/18, while VHDL accepted at cycles 4/5/6/7; cycle equality was not
required. The selected directed oracles separately checked response
cardinality and final write. This is same-profile strict **synthetic classic**
runtime parity, not an ISA or other-protocol result.

This supplies additional original P1-D strict assertion-policy and
cross-backend evidence without relabeling selected external CV32E40S or
PicoRV32 compatibility results as strict. The existing strict SV assertion
sentinel and strict VHDL assertion mutant remain the separate negative
checks; this two-positive run did not repeat them. External strict warning
support, broader real-profile parity and per-test qualification remain
Open under the frozen P1-D criterion. No checklist, ledger or gate ID changed.

Verification was source-only preflight and one mocked compile-command check,
followed by exactly one serial real SV and one real VHDL job. Python syntax
and staged diff checks passed. No production source changed.
