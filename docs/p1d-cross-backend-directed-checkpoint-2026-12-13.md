# P1-D four-event SV/VHDL directed comparison

The [bounded runner](../scripts/p1d_cross_backend_directed.py) executed one
Verilator SystemVerilog case followed by one GHDL VHDL-2008 case in separate
temporary build roots. Its [raw receipt](p1d-cross-backend-directed-2026-12-13.json)
pins the two fixture bytes, memory image, simulator binaries, effective
compile/run argv, resource gates, raw tool output, rendered harness hashes,
structured validator results and first-mismatch decision. Each launch had at
least 12 GiB available memory and 4 GiB free `/tmp`.

Both backends returned `pass` at `directed`, `smoke_only=false`, with four
accepted requests, four responses, one completion, and no first mismatch.
The independently supplied operation sequence was write `0xA1B2C3D4` at
byte address `0x20`, read it back, write signature `5` at `0x3C`, then write
final value `0xC0DEF00D` at `0xFC`. The normalized `we`, byte address,
write data and response data matched across all four events. SV reported
cycles 12/14/16/18; VHDL reported cycles 4/5/6/7. The check preserves those
backend-specific cycles and verifies ordering separately, without claiming
cycle equality. The existing VHDL address mutant remains a distinct negative
oracle in `tests/test_per_test_vhdl_rtl_mutant.py`.

This advances frozen P1-D clause (3) for one synthetic classic 32-bit profile.
It does not qualify real cores, other protocols, wider widths, strict VHDL
mode, or P1-C ISA results. The four-event result is behavioral directed
evidence; the earlier VHDL signature-only prefix check is not promoted by
this run. The frozen checklist and 13-ID ledger were not edited.

Verification was one focused real Verilator build/run and one GHDL
analysis/elaboration/run, followed by syntax and diff checks. The receipt
records 4.885 s SV and 0.085 s VHDL elapsed times. Its process RSS field is
cumulative child `ru_maxrss`, not an isolated per-command peak. No production
code or existing test was changed, and no broader suite was run.
