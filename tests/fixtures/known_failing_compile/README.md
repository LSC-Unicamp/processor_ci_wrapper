# known_failing_compile fixture

## Purpose
Known-failing regression fixture. Deliberately malformed SystemVerilog so
that Verilator fails during compilation. Exercises the compile-error branch of
the real validation logic.

## Files
- `processorci_top.sv` — intentionally invalid wrapper source.

## Expected validation result
| Field | Expected value |
|-------|----------------|
| status | `compile_error` |
| stage | `compile` |
| reason | non-empty (Verilator diagnostic) |

## Provenance
Explicit synthetic fixture; independent of external repos/network. Exercises
actual validation logic (Verilator compilation), not signature-only
certification.
