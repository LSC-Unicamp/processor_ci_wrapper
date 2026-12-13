# P2-A selected AXI4-Lite and AHB-Lite observation checkpoint

Risk: high cross-tool interface classification. The authorized budget was one
tiny Verilator AXI4-Lite observation, one tiny GHDL AHB-Lite observation, their
in-memory incomplete/mismatch controls, syntax and diff checks. This extends
the existing finite classifier test, not the frozen checklist.

The selected Verilator AXI4-Lite master source is 797 bytes, SHA-256
`fe018293df2cc50e45786cdc0175878d6929f8f0623ed08a4bb03bef98cb4881`.
Its 19 exact 32-bit master-profile pins were observed from real Verilator JSON
with an `unclassified` interface, then classified `axi4-lite`. The test compares
the observer's selected-source pin against these source bytes. Removing
`ARREADY` yielded `unknown`, changing `WSTRB` to eight bits yielded
`unsupported`, and changing source bytes after observation yielded `unknown`.

The selected GHDL AHB-Lite master source is 528 bytes, SHA-256
`f0f3346107c71bcabd06ff42255d95d60e3aecf2ee63a6a0de51c03b38c8f245`.
The first GHDL XML/synthesis observation failed in the intermediate Verilator
reader: GHDL preserved uppercase port spellings while the reader received
lowercase VHDL role names and rejected all eight as unused. This is an observer
case-handling defect, not evidence against the AHB profile. The supervisor
authorized one targeted retry. The corrected intermediate observation now
collects only port widths under `unclassified`; the final VHDL stage still
checks original/synthesized names, directions and widths and applies the
explicit caller roles for classified calls. The retry passed, identifying the
eight exact AHB-Lite master pins as `ahb-lite`. Removing `HREADY` yielded
`unknown`, reversing `HWRITE` yielded `unsupported`, and source drift yielded
`unknown`. No bus transaction was simulated.

Commands and outcomes:

- `python -m pytest -q tests/test_p2a_observed_protocol.py -k 'real_axi4lite or real_ahblite'`: AXI passed; AHB failed at intermediate casing (`1 passed, 1 failed`).
- `python -m pytest -q tests/test_p2a_observed_protocol.py -k real_ahblite`: corrected AHB passed (`1 passed, 3 deselected`). This is the one authorized extra observation.
- `python -m py_compile core/ghdl_port_evidence.py tests/test_p2a_observed_protocol.py` and staged diff check: commit preflight.

Frozen P2-A clause assessment:

1. Selected scalar SV/VHDL tops have tool-grounded typed ports and resolved
   widths, including earlier parameter/generic cases. The real-core record,
   generic and hierarchy coverage required for general production support is
   incomplete.
2. Finite 32-bit Wishbone, AXI4-Lite and AHB-Lite master signatures now each
   have at least one real selected-top tool observation. Recognition is a
   separate API from mapping; incomplete, mixed, custom and incompatible
   signatures fail closed. Other naming/direction/width variants and actual
   electrical protocol behavior remain unqualified.
3. Prior selected-top role classification reports a legacy `two_memory`
   disagreement without inferring backing storage. General physical topology
   and production selection remain unproved.

P2-A remains **Open** under the unchanged frozen criterion. The AXI/AHB
observations are synthetic selected cores, not evidence that generated public
wrappers select or correctly bind these protocols.
