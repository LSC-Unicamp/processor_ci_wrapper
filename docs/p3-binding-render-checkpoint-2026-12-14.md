# Phase 3 binding and rendering checkpoint

This slice extends the [initial workflow](p3-initial-mcp-workflow-2026-12-14.md) without changing the frozen checklist or the existing `main.py` commands. The CLI owns both operations; the stdio MCP server forwards to it.

## Operations

`propose-connections --selection-id ID` derives the complete identity and timing bindings for an exact named adapter profile. A client may instead pass a complete JSON list through `--connections-json`. Each row has `core_port`, `wrapper_signal`, and `operation`. The only admitted timing rows are `clk_i → clk_core` with `identity` and `rst_ni → rst_core` with `invert`; all adapter endpoints must map by their exact selected names with `identity`. Wrong or omitted endpoints, operations and same-width substitutions are rejected. The result is an immutable `binding` ID. The MCP `propose_connections` tool accepts the same list as a typed argument.

`render-wrapper --binding-id ID` rechecks the project, selected adapter and exact binding, then calls the existing named adapter renderer. It checks every generated instance association against the admitted binding, hashes the selected source, renderer, template and adapter inputs, and saves an owner-only candidate under the state directory. Its JSON result contains the relative artifact path and SHA-256. The MCP `render_wrapper` tool calls the same operation. Rendering does not replace a public output or invoke a model.

The finite named-adapter rendering set is the 32-bit AHB-Lite Single, AXI4-Lite Single/Dual, and simple AXI4 Single/Dual profiles in SV and VHDL. The [direct Wishbone extension](p3-direct-wishbone-workflow-checkpoint-2026-12-14.md) adds only the pinned PicoRV32 Single and VexRiscv Dual SV candidates. Generic direct Wishbone, extra source files, arbitrary parameterized tops, custom interfaces, optional feature negotiation, and source sets with unconsumed includes, defines, flags or generators still need their own binding paths. A selected catalog entry may therefore be unavailable at the binding step; that is reported as an input error, with no candidate artifact.

## Verification and limits

Focused tests exercised CLI and MCP binding/rendering parity, wrong same-width mapping refusal, source drift, private artifact hashing, and real Verilator/GHDL port observation. The generated AXI4-Lite Single SV candidate passed Verilator lint and its VHDL counterpart passed GHDL analysis. Eight additional named profile/frontend combinations generated and passed the corresponding HDL syntax check. These compile checks validate the first rendering path; the candidate status remains `rendered_unvalidated`. The separate [candidate validation checkpoint](p3-candidate-validation-checkpoint-2026-12-14.md) describes the fixed compile and behavioral operations.
