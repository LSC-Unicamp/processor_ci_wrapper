# P1-B VHDL memory pin requalification — 2026-12-13

Foundation `2c7df4c` added a default-off seeded wait profile to
`internal/memory.vhd`. Its current SHA-256 is
`78665abcab877a986ff0c30c1acdc6ca575971a9e893962495bfd8910fc8003d`.
The selected T02x bundled-sink guard in `core/hdl_process.py` still required
the preceding memory bytes. This change updates that exact guard and active
current-source test pins. The resulting `core/hdl_process.py` SHA-256 is
`63b279f1650f8883be451192001e52b0edb8cc77fc0020e997550a39599c2367`.
The exact current `main.py` and nested active test-file pins were also
requalified where they blocked the directly implicated pure preflights.

The first focused pure invocation returned 14 passed and four preflight
failures: the four active current-source tests still pinned an older
`main.py` digest. After that exact pin update, the same invocation returned
17 passed and one preflight failure on the nested
`tests/test_p4a_axi4lite_public_sv_dual_active.py` digest. After that exact
pin update, the same invocation returned **18 passed in 0.34 s**. Both
intermediate failures occurred before any HDL launch. Python syntax and staged
diff checks passed. No GHDL, Verilator, model, or broad suite ran.

Saved historical receipts and their original source identities were retained.
No VHDL RTL or frozen checklist/criterion changed. The seeded VHDL memory
profile remains a bounded implementation increment; P1-B still needs its
declared per-port and topology qualification before closure.
