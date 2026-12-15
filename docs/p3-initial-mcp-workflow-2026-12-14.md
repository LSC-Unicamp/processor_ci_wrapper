# Phase 3 initial Wrapper workflow

This is the first executable slice of the [Phase 3 plan](p3-mcp-repair-architecture-plan-2026-12-14.md). It exposes project inspection, selected-top port observation, bus detection, and provisional adapter selection through a host-owned CLI and a thin optional MCP server. Existing `main.py` generation and validation commands remain available. The frozen checklist is unchanged.

## CLI and MCP use

Create a private state directory outside the selected source checkout:

```sh
mkdir -m 700 /tmp/wrapper-workflow-state
python -m core.workflow_cli inspect-project \
  --config /absolute/path/to/neutral-config.json \
  --source-root /absolute/path/to/clean-source-checkout \
  --state-dir /tmp/wrapper-workflow-state \
  --frontend verilator
```

The response has an `id`. Pass it as `--project-id` to `inspect-interface`; pass that result's `id` as `--interface-id` to `detect-bus`; pass the detection `id` as `--detection-id` to `list-adapters` and `select-adapter --adapter-id ID`. Pass the selection `id` as `--selection-id` to `propose-connections`; pass the binding `id` as `--binding-id` to `render-wrapper`. Pass the candidate `id` as `--candidate-id` to `compile-wrapper`, then the compile `id` as `--compile-id` to `validate-wrapper`. `read-result --result-kind compile|validation --result-id ID` reads a saved result. Use `--frontend ghdl` for a selected VHDL job. Every operation returns JSON. Input errors return exit status 2 and `status: input_error`. The [binding checkpoint](p3-binding-render-checkpoint-2026-12-14.md) and [validation checkpoint](p3-candidate-validation-checkpoint-2026-12-14.md) document the added operations.

For a stdio MCP server, install the optional `fastmcp==4.2.6` dependency and run:

```sh
python -m core.workflow_mcp \
  --config /absolute/path/to/neutral-config.json \
  --source-root /absolute/path/to/clean-source-checkout \
  --state-dir /tmp/wrapper-workflow-state \
  --frontend verilator
```

The MCP tools are `inspect_project`, `inspect_interface`, `detect_bus`, `list_adapters`, `select_adapter`, `propose_connections`, `render_wrapper`, `compile_wrapper`, `validate_wrapper`, and `read_result`. The config, checkout, frontend and state directory are fixed at server startup. MCP calls the same CLI operations through subprocesses and has no provider or model setting. An external agent may use these tools at the start of creation, but a model is not required for recognized profiles.

## Current evidence boundary

`inspect-project` resolves a neutral job, pins its effective-job digest, config bytes, clean Git revision, selected source bytes and frontend version. `inspect-interface` calls Verilator or GHDL to observe the selected top. This initial port observer does not consume job includes, generated sources, defines, extra flags, generators or nondefault VHDL libraries; it returns `unsupported` for those jobs. Source or config drift invalidates subsequent operations.

`detect-bus` uses the existing finite signature detectors and selected Single/Dual profile admission. It reports unknown or unsupported interfaces without a guessed fallback. `list-adapters` returns only catalog entries for the detected profile and frontend. `select-adapter` records a source-pinned **candidate for binding**, with no qualification claim. Binding and rendering now cover exact named adapter endpoints; requested optional features and transaction behavior remain outside this slice.

Candidate compilation and fixture-pinned behavioral validation now use the same host-owned workflow. The [pinned direct Wishbone extension](p3-direct-wishbone-workflow-checkpoint-2026-12-14.md) covers PicoRV32 Single and VexRiscv Dual; generic direct Wishbone and other real cores remain outside this finite path. Ambiguous bus hypotheses and adapter state-machine repair remain separate proposal paths under the Phase 3 plan.

## Focused verification

The initial workflow tests exercise real Verilator and GHDL top observations, Single/Dual and simple AXI4 discrimination, unknown and unconsumed-include refusal, source/config drift, CLI return codes, and MCP-to-CLI parity. They do not qualify a public generated wrapper or close Phase 3.
