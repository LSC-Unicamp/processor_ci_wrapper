# How Wrapper works

1. **Load selected inputs.** Wrapper reads the processor configuration and ordered effective HDL source set. Neutral jobs keep their validated source and execution choices together; flat inputs remain for existing callers.
2. **Resolve the interface.** Checked source observations and authored interface data select direct bus connections or a supported adapter. Selected profiles reject missing or mismatched evidence. The explicit legacy model route may assist when connections are missing.
3. **Render a candidate.** `core/generation/` uses the selected bindings, `templates/`, and `internal/` adapters to produce SystemVerilog or VHDL. Supported routes check input and output integrity before candidate promotion.
4. **Validate behavior.** The model-free validator compiles the effective job and runs a directed ProcessorCI memory and response harness where supported. Results record the actual tool boundary. A compile pass alone is not a behavioral pass.
5. **Publish a handoff.** The integration report can capture the selected effective job and existing validation result for downstream consumers.

`main.py` coordinates ordinary generation. `core.workflow_cli` exposes bounded steps for explicit review and optional MCP assistance. See [limitations](limitations.md) before treating a selected profile as a general bus implementation.
