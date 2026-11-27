# Legacy Wrapper effective-input capture (2026-11-26)

The paired [JSON capture](legacy-wrapper-effective-input-baseline.json) freezes the five pinned RV-Bench configs against Wrapper commit `08a375a` or later documentation-only commits. It records raw config SHA-256, source Git revision, ordered `files`/`sim_files`/`source_files`, field presence states, Wrapper's current selected list, dependency-orderer result before discovery, include dirs, declared libraries/generics, flags, and exact `validate_wrapper_simulation` argv (plus stable `{BUILD_DIR}` normalized copies). Captured argv was emitted by the current Wrapper function with `_run_capture` intercepted; **no compiler or simulator command in this file was executed**, and no validation outcome is inferred. The synthetic build directory paths in exact argv existed only during capture. `verilator --version` was 5.054 and `ghdl --version` was 6.0.0.

| Config | Source state | Legacy Wrapper selection before discovery | Captured argv |
|---|---|---|---|
| `ibex` | 58 normal and 8 sim RTL files present | 58 `files`; `sim_files` is not selected by `main.py` | Verilator compile and runtime command shapes |
| `neorv32` | 20 VHDL files present | 20 `files` | GHDL import, elaborate, run shapes; `--work=work` |
| `vexriscv_minimal` | Generated `VexRiscv.v` absent at pinned checkout | One selected RTL path, separate 16 Scala `source_files` | Unavailable without running generator `pre_script` |
| `F03x` | 9 VHDL files present | 9 `files` | GHDL import, elaborate, run shapes |
| `T02x` | 7 VHDL files present | 7 `files`; null connection bindings retained in raw config | GHDL import, elaborate, run shapes |

The capture is a **read-only API projection**, not a full `main.py` execution. `main.py` calls `process_verilog`/`process_vhdl`, may discover extra dependencies, then generates a wrapper through interface mapping before calling `simulate_to_check` (`main.py:201-286, 315-397`). Those stages were not run; the captured include flags are direct `-I` projections of config `include_dirs`, so this file cannot certify the final generated-wrapper compiler argv. Existing overlay wrapper artifacts were used only to satisfy the validation API's wrapper-file check. Reproduce the full argv once source preparation and deterministic mapping are available; classify every difference rather than replacing this capture.

## Concrete contract and consumer gaps

- `main.py:201,244` selects truthy `files` before `sim_files`. The neutral package's current legacy simulation projection uses truthy `sim_files` first (`processor_ci_configuration_contracts/core.py:133`). `ibex` is the distinguishing case (58 versus 8). `cfg01-api-decision.md` explicitly requires a **Wrapper consumer-specific** projection; the neutral package has not implemented that projection yet. Do not use its RV-Bench projection as Wrapper's selected sources.
- At this baseline's capture commit, `neorv32.json` declared `work_library="neorv32"` but `main.py` did not forward it, so the captured API path emitted `--work=work`. Commit `8461dc6` later forwards explicit VHDL libraries: the current `main.py` path imports neorv32 sources into `neorv32` and the wrapper/harness into `work`. The frozen capture remains historical evidence; its effective `--work=work` mismatch and command drift require explicit CFG-02 reconciliation before consumer migration.
- `main.py:356` passes `generic_map` to VHDL wrapper generation, while `main.py:380-397` does not pass `vhdl_generics` to the validation API. None of these five configs has a `generic_map`; this is a consumer-path gap to compare on a generic-bearing fixture before claiming binding equivalence.
- `main.py:340` derives `second_memory` from `interface.memory_interface == 'Dual'`; `two_memory` does not decide the harness selection. For `neorv32`, `F03x`, and `T02x`, the two notions conflict. The contract's separate memory organization and bus topology fields are necessary; the observed legacy selection must be retained during shadow comparison.

The accepted-edge instrumentation commit supplies only trace evidence. Signature success remains smoke-only; an expected ordered bus oracle, response cardinality and testcase completion remain pending.

## Read-only regeneration check

Run `python -m scripts.legacy_wrapper_capture --baseline docs/legacy-wrapper-effective-input-baseline.json --rv-bench-root /home/gabcro/Code/Processor_CI/RV-Bench` from this Wrapper checkout. The check compares all five current raw legacy input projections, config SHA-256s, source Git HEADs, ordered pre-discovery RTL, missing-source status, and the four available normalized validation-API command lists. It substitutes `{SOURCE_ROOT}`, `{RV_BENCH_ROOT}` and `{BUILD_DIR}` for relocation and temporary build paths. The VexRiscv generated RTL remains absent; its result is explicitly `unavailable_source_or_wrapper` with no command capture. Commands are intercepted, not executed, and generated harness files stay in disposable build directories. This establishes the pinned API projection only; final `main.py` generated-wrapper argv and executable outcomes remain open.
