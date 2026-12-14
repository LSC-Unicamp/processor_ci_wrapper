# Pinned VexRiscv Dual public simulation selection

Foundation: accepted Wrapper `d32a06f`. This default-off generation route
selects the fixed [VexRiscv Dual simulation renderer](p2b-vexriscv-dual-selected-renderer-checkpoint-2026-12-14.md)
without entering the legacy model or Scala preparation path. The selected
RV-Bench config has a `pre_script`, but this route requires the **already
generated** one-file `VexRiscv.v` at the exact pinned checkout and never
reruns SBT. Its source hash, config hash, checkout HEAD, saved Verilator
observation/tool pins, complete direct plan, and corrected endpoint hash
are replayed before staging and again before promotion. A changed config,
top, source, role, tool, plan or endpoint rejects.

Selection is explicit through `build_wrapper(vexriscv_dual_simulation=...)`
or four generation CLI values: `--vexriscv-dual-stage SIMULATION`,
`--vexriscv-sink-policy error-free-sink-v1`,
`--vexriscv-core-sink-quiescence-input core_sink_quiesced_i`, and
`--vexriscv-data-sink-quiescence-input data_mem_sink_quiesced_i`.
All four exact values are required. Other stages, sink policies, missing
quiescence inputs, conflicting generation options, and `--validate` usage
reject. The candidate's two quiescence signals are external sink
attestations; selecting their names does not prove a sink can provide them.
This route does not accept `--require-selected-p2b-binding`, which currently
certifies only its existing named AXI selections.

The three focused pure public-route tests passed. They exercised the actual
pinned render path without `process_verilog`, SBT or interface extraction,
rejected invalid selections before staging while preserving known-good
bytes, and checked that an omitted selection still enters the legacy route:

```text
python -m pytest -q --tb=short tests/test_p2b_vexriscv_public_selection.py
3 passed in 0.26s
```

Python syntax and staged diff checks passed. No HDL compiler, simulator,
model or Scala generator ran. The generated candidate is simulation-only;
the route does not establish real-top execution, sink quiescence, physical
memory count, general Wishbone/AXI behavior, or P2-B/P4-A closure. Frozen
checklist and ledger are unchanged.
