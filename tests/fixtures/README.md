# Wrapper regression fixtures and pinned binding input

The executable wrapper fixture subdirectories in this directory are **SYNTHETIC** model-free regressions. They cannot count as real-core behavior. The root-level `f03x_typed_vhdl_binding.json` is a separate pinned **real-core-derived binding projection** from the selected F03x source and overlay; it is not executable RTL, and its focused equality test requires the pinned local RV-Bench checkout. Neither kind of fixture alone qualifies real-core behavior.

## Purpose
These fixtures are used by `tests/test_regression_fixtures.py`. They exercise the **real** validation logic in `core/hdl_process.py` (`validate_wrapper_simulation`): Verilator compilation, simulation execution, `_parse_signature` (full address + data match), and observed BUS trace evidence. The legacy fixtures remain signature-only by default. The new `directed_workload` fixture uses the explicitly named opt-in classic profile and a production response/plan gate; it does not qualify a real core.

## Convention
Each fixture is a subdirectory containing:
- A `processorci_top.sv` wrapper source that is compiled and simulated by `validate_wrapper_simulation` (via Verilator).
- A `README.md` documenting the purpose, the WRAP-01 / P0 fixture manifest (origin/synthetic label, source revision, exact config, compiler/simulator version, memory image, expected transaction list, failure category, expected signature), the expected validation result (status / stage / reason / provenance fields), and gate alignment.

The `wrapper_path` passed to `validate_wrapper_simulation` is the `processorci_top.sv` in each fixture directory; `files_list` is left empty so the fixture is self-contained (the harness supplies `verification_top.sv`, `memory.sv`, the bus adapters, and `soc_main.cpp`). `build_dir` is pointed at a per-test temporary directory so runs are isolated and do not clobber the repository `build/` directory.

## Fixtures

| Fixture | Origin | Intended status | Intended stage | What it validates |
|---------|--------|-----------------|----------------|-------------------|
| `known_good` | synthetic | `pass` (smoke-only) | `runtime` | Produces the expected signature `(0x3C, 0x5)`; signature-smoke example only, no behavioral oracle, no behavioral pass/failure asserted. |
| `known_failing_compile` | synthetic | `compile_error` | `compile` | Invalid SystemVerilog fails Verilator compilation before simulation. |
| `known_failing_signature` | synthetic | `signature_missing` | `signature` | Valid wrapper that simulates but never produces the signature `(0x3C, 0x5)`. |
| `signature_pass_behavior_fail` | synthetic | `pass` (smoke-only) | `runtime` | Produces the expected signature `(0x3C, 0x5)` PLUS an additional wrong transaction `0x3C,0x9`; behavior-unqualified, no behavioral oracle, no behavioral pass/failure asserted. |
| `directed_workload` | synthetic | `pass` (named directed) or `directed_failed` with `-DINJECT_EXTRA` | `directed` | Store/read response, signature and final tohost completion under the fixed classic plan; an extra accepted write fails the same gate. |

## Expected result fields (provenance)
Each assertion checks the structured result dict returned by `validate_wrapper_simulation`:
- `status` — e.g. `pass`, `compile_error`, `signature_missing`
- `stage` — e.g. `runtime`, `compile`, `signature`
- `reason` — human-readable diagnostic/provenance string
- `smoke_only` — `True` for the legacy signature-only results and failed/unsupported directed attempts; only the passing named synthetic directed profile clears it
- `signature_found` — whether `_parse_signature` found `(0x3C, 0x5)`
- `transaction_validation.trace_consistent` — whether ordered transactions + end-of-sim marker were observed (trace-level evidence only, NOT protocol validation)

## Gate alignment (WRAP-01 / P0)
- The pinned `known_good` case produces the expected signature `(0x3C, 0x5)` but is reported smoke-only because the validator has no behavioral oracle; it is NOT a full behavioral pass.
- The pinned `signature_pass_behavior_fail` case produces the expected signature PLUS an additional wrong transaction; it is reported smoke-only and is behavior-unqualified — no behavioral pass/failure is asserted.
- The pinned `known_failing_compile` and `known_failing_signature` cases are known-failing integration cases.
- All fixtures are labeled synthetic and are not real core regressions.

## Notes
- Fixtures are deliberately minimal and synthetic; no real processor commit is required, keeping the test suite hermetic and fast.
- Build artifacts are gitignored via the repository `build/` rule.
