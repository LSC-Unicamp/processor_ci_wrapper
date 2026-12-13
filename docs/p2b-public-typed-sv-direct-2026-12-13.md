# Bounded public typed SV direct route

Risk: **high**, because `build_wrapper` is a public generation API. Validation budget: one focused real Verilator observation/render/lint test, its pure rejection cases, the directly implicated strict-mapping route tests, syntax and diff checks. No full suite, model call, or RTL simulation.

`build_wrapper(..., typed_sv_direct=TypedSVDirectSelection(...))` now consumes an explicit `InterfaceSpec`, `ConnectionPlan`, per-port roles, and source SHA-256 pin for one unprepared SystemVerilog file. The flat config must contain only `files`, `top_module`, and an exact Wishbone Single interface. The wrapper specification must match the ten fixed 32-bit core-side signals in the selected standard template. The route uses Verilator port evidence, the existing direct-plan validator and checked instance renderer. It generates the standard wrapper in a private staging directory, lints it with the selected core under `SIMULATION`, checks the source/config/candidate bytes, and atomically promotes it. Other generation selections are rejected before config access. Existing CLI commands and omitted-argument behavior retain the legacy path.

The focused synthetic top passed real Verilator observation and generated-wrapper lint, then promoted a wrapper with explicit clock, reset, address and ACK associations. A changed source pin, duplicate JSON config key, duplicate typed plan bindings, and conflicting route selection failed while a known-good output was preserved. The first fixture attempt failed lint on a missing source timescale; the fixture was corrected and the focused test passed. Exact commands and results:

- `python -m pytest -q tests/test_p2b_public_typed_sv_direct.py`: 3 passed.
- `python -m pytest -q tests/test_strict_mapping_generation_route.py`: 5 passed, 2 subtests passed.
- `python -m py_compile main.py tests/test_p2b_public_typed_sv_direct.py`: passed.
- `git diff --check`: passed.

This qualifies only the opt-in fixed-width synthetic direct-plan generation and syntax path. Lint does not establish Wishbone runtime behavior, physical electrical semantics, adapter transformations, VHDL parity, model-selected plans, general P2-B support, or M2 closure.
