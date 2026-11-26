# Wrapper regression fixtures

This directory holds explicit, synthetic regression fixtures used by
`tests/test_regression_fixtures.py`. They exercise the real validation logic in
`core/hdl_process.py` (`validate_wrapper_simulation`), not signature-only
certification, and are independent of external core commits, RTL repos,
Ollama, or network access.

## Convention

Each fixture is a subdirectory containing:
- A `processorci_top.sv` wrapper source that is compiled and simulated by
  `validate_wrapper_simulation` (via Verilator).
- A `README.md` documenting the purpose, expected validation result
  (status / stage / reason), and provenance.

The `wrapper_path` passed to `validate_wrapper_simulation` is the
`processorci_top.sv` in each fixture directory; `files_list` is left empty so
the fixture is self-contained (the harness supplies `verification_top.sv`,
`memory.sv`, the bus adapters, and `soc_main.cpp`).

## Fixtures

| Fixture | Intended status | Intended stage | What it validates |
|---------|-----------------|----------------|-------------------|
| `known_good` | `pass` | `runtime` | A correct wrapper produces the expected signature `(0x3C, 0x5)`. |
| `known_failing_compile` | `compile_error` | `compile` | Invalid SystemVerilog fails Verilator compilation. |
| `known_failing_signature` | `signature_missing` | `signature` | Valid wrapper that simulates but never produces the signature. |
| `signature_pass_behavior_fail` | `signature_missing` | `signature` | Address matches the target but data is wrong: catches naive signature-only scans. |

## Expected result fields (provenance)

Each assertion checks the structured result dict returned by
`validate_wrapper_simulation`:
- `status` — e.g. `pass`, `compile_error`, `signature_missing`
- `stage` — e.g. `runtime`, `compile`, `signature`
- `reason` — human-readable diagnostic/provenance string

## Notes

- Fixtures are deliberately minimal and synthetic; no real processor commit is
  required, keeping the test suite hermetic and fast.
- `build_dir` is pointed at a per-test temporary directory so runs are
  isolated and do not clobber the repository `build/` directory.
