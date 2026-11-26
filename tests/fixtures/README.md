# Wrapper regression fixtures — all SYNTHETIC

Every fixture in this directory is **SYNTHETIC**: an explicit, model-free regression fixture. No external core commit, RTL repo, Ollama, or network access is required. Synthetic fixtures cannot count as a real core regression; they are pinned regression cases only.

## Purpose
These fixtures are used by `tests/test_regression_fixtures.py`. They exercise the **real** validation logic in `core/hdl_process.py` (`validate_wrapper_simulation`): Verilator compilation, simulation execution, `_parse_signature` (full address + data match), and behavioral transaction validation — **not** signature-only certification.

## Convention
Each fixture is a subdirectory containing:
- A `processorci_top.sv` wrapper source that is compiled and simulated by `validate_wrapper_simulation` (via Verilator).
- A `README.md` documenting the purpose, the WRAP-01 / P0 fixture manifest (origin/synthetic label, source revision, exact config, compiler/simulator version, memory image, expected transaction list, failure category, expected signature), the expected validation result (status / stage / reason / provenance fields), and gate alignment.

The `wrapper_path` passed to `validate_wrapper_simulation` is the `processorci_top.sv` in each fixture directory; `files_list` is left empty so the fixture is self-contained (the harness supplies `verification_top.sv`, `memory.sv`, the bus adapters, and `soc_main.cpp`). `build_dir` is pointed at a per-test temporary directory so runs are isolated and do not clobber the repository `build/` directory.

## Fixtures

| Fixture | Origin | Intended status | Intended stage | What it validates |
|---------|--------|-----------------|----------------|-------------------|
| `known_good` | synthetic | `pass` | `runtime` | A correct wrapper produces the expected signature `(0x3C, 0x5)` with ordered transactions + `COMPLETE` → full behavioral `pass` (not smoke-only). |
| `known_failing_compile` | synthetic | `compile_error` | `compile` | Invalid SystemVerilog fails Verilator compilation before simulation. |
| `known_failing_signature` | synthetic | `signature_missing` | `signature` | Valid wrapper that simulates but never produces the signature `(0x3C, 0x5)`. |
| `signature_pass_behavior_fail` | synthetic | `signature_missing` | `signature` | Address matches target (`0x3C`) but data is wrong (`0x9`): a naive address-only scan would pass, but `_parse_signature` requires both addr AND data. |

## Expected result fields (provenance)
Each assertion checks the structured result dict returned by `validate_wrapper_simulation`:
- `status` — e.g. `pass`, `compile_error`, `signature_missing`
- `stage` — e.g. `runtime`, `compile`, `signature`
- `reason` — human-readable diagnostic/provenance string
- `smoke_only` — `False` when the result rests on full behavioral validation; `True` only when it rests on the legacy signature alone
- `signature_found` — whether `_parse_signature` found `(0x3C, 0x5)`
- `transaction_validation.fully_valid` — whether ordered accepted transactions + explicit completion were observed

## Gate alignment (WRAP-01 / P0)
- The pinned known-good case passes the named bus invariant (ordered accepted transactions + explicit completion) under the supported profile; its signature hit is a full `pass`, not `smoke_pass` only.
- The pinned `signature_pass_behavior_fail` case fails the named bus invariant: a signature pass would hide a fault, but real validation reports `signature_missing`.
- All fixtures are labeled synthetic and are not real core regressions.

## Notes
- Fixtures are deliberately minimal and synthetic; no real processor commit is required, keeping the test suite hermetic and fast.
- Build artifacts are gitignored via the repository `build/` rule.
