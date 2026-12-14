# Fixed VexRiscv Dual simulation renderer

Foundation: accepted Wrapper `389763d`. The renderer consumes the exact
source-pinned `vexriscv-dual-direct-plan/v1` and replays both original-top
admissions before returning text. It also checks the corrected standalone
endpoint source SHA-256
`d9fab606790b222f9716f1dfbf431799cfeebe604292a9c2715199f986c01a12`.
The original VexRiscv source remains pinned at
`465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f`.

The fixed `processorci_top` has one Processor instance with all 27 original
ports and two separate `vexriscv_wb_word30_endpoint` instances. The
instruction endpoint is `READ_ONLY=1`; its X-valued CPU write-data output is
left open, its endpoint input is typed zero, and the exported 32-bit
`core_data_out` comes from the endpoint's zero output. The data endpoint
preserves its write data. Each endpoint has separate external WB request
and response ports and its own required `*_sink_quiesced_i` input. The
explicit `error-free-sink-v1` policy ties each sink ERR input low while
keeping each endpoint's CPU ERR output wired to the Vex top. The one-bit
active-high CPU and endpoint reset is `rst_core = ~rst_n`. No
`PIPELINED_WISHBONE` parameter is emitted.

Before returning text, a pure receipt parses and compares the complete
Processor and both endpoint port maps, including 27 Processor edges, all
23 edges on each endpoint, and both READ_ONLY parameter values. It rejects
wrong or missing plans and sink policy, swapped instruction/data or
same-width control edges, altered zero defaults, missing/duplicate edges,
and changed endpoint source. The focused pure test passed:

```text
python -m pytest -q --tb=short tests/test_p2b_vexriscv_dual_selected_renderer.py
1 passed in 0.23s
```

Python syntax and staged diff checks passed. This is a deterministic
candidate renderer only. No public route, HDL compile, real Vex top run,
physical storage conclusion, sink-quiescence proof, or broader protocol
claim follows from the text receipt. Frozen checklist and ledger are
unchanged.
