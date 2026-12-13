# P1-B masked VHDL Memory current-source pins — 2026-12-13

This is the serial requalification after the selected byte-mask behavior
commit. `internal/memory.vhd` now has SHA-256
`6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4`.
The selected T02x bundled-sink guard in `core/hdl_process.py` and only active
current-source test pins were updated to those bytes. The resulting
`core/hdl_process.py` SHA-256 is
`d8352c50c0c88ca01ae841a64c3ba1b871654b7160bd3283b0dcd6835664aeea`.
Saved historical receipts and fixture bytes were not rewritten.

The directly implicated pure T02x receipt, source, NEORV32 source, wrong
digest and SV dual guard checks passed: **18 passed in 0.48 s**. Python syntax
and staged diff checks passed. No HDL compiler, simulator, model or broad
suite ran in this requalification. The selected GHDL masked-memory behavior
was checked in the separate feature checkpoint. P1-B remains Open; public
selection, generated-wrapper execution and physical topology qualification
remain outstanding.
