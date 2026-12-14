# P4-B Simple reset preflight after the VHDL Dual pin repair

The [Simple reset requalification](p4b-simple-single-current-reset-requalification-2026-12-14.md)
ran against `main.py` SHA-256
`3c2f4af8d442dae7c7b86eaeb9632e7870e8588f308f7628c55f5db69d5eabc9`.
Its raw SV and VHDL execution receipts retain that exact pin. The later
[compatibility pin repair](p4a-simple-guard-pin-compatibility-2026-12-14.md)
changed only the VHDL Dual preflight adapter SHA and representative helper
source pins. It did not edit the selected Simple adapter or renderer.

The two live Simple reset tests now pin `main.py` SHA-256
`0990e206372ad2f83530ccbe75ff3b3bd6519ad6a46e82e3e217f9e534b4c56b`
and the current imported selection helpers. A source-only preflight checked
every test pin and rendered each selected reset companion with the current
public route. The resulting candidate SHA-256 values were unchanged:

| Language | Current selected candidate SHA-256 |
| --- | --- |
| SV | `8637de6afdf17bbfc21f9e138caba6a4fa1a7ae52e5a578ad7312aff81fe2dcf` |
| VHDL | `880cf38d090df06417b33be357a219e21dbac589a96ae2b8dd98afc054c2eb60` |

The source-only check reported `P4B_SIMPLE_MAIN_PIN_PREFLIGHT_PASS`.
Python syntax and diff checks passed. There was no new HDL compile or run;
the earlier reset behavior evidence remains attached to identical selected
candidate bytes and its original executed source pin. The frozen checklist
and supported eight-route scope are unchanged.
