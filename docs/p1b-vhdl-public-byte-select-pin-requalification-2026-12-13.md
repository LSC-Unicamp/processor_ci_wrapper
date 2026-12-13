# P1-B public VHDL selector current-source pins — 2026-12-13

This serial requalification follows the default-off public selector commit.
The current `main.py` SHA-256 is
`65bdd7304600bafa41e1ca9c92de5aab83fd3d546fac4dfb90cbc272cc944c58`;
the current `core/hdl_process.py` SHA-256 is
`b2fb1c8590b8269c84bbe366ccbce6aac965ac29250dd77888937fe9eee10c39`.
Only active current-source pin assertions were updated. Saved historical
receipts, HDL sources, and the frozen checklist were not changed.

The directly implicated pure source, selected T02x receipt, wrong-digest,
NEORV32 source, SV dual guard, and new public selector controls passed:
**19 passed in 0.45 s**. Python syntax and staged diff checks passed. The
active generated VHDL AXI4-Lite test's main source pin was updated but its
GHDL scenario was not rerun; the separate selected memory-mask feature
checkpoint contains this lane's one GHDL run. No broad suite ran.
