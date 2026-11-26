# known_failing_signature fixture — SYNTHETIC

## Origin / provenance
**SYNTHETIC fixture.** Explicit, model-free regression fixture. No external core commit, RTL repo, Ollama, or network access is required. It cannot count as a real core regression; it is a pinned regression case only.

## Purpose
Known-failing regression fixture. A syntactically valid `processorci_top` that compiles and simulates but never asserts a bus cycle, so the expected signature write (address `0x3C`, data `0x5`) is never produced. `_parse_signature` finds nothing and `validate_wrapper_simulation` reports `signature_missing` at stage `signature`. This is a genuine behavior failure: the design is structurally correct and simulates, but it does not exhibit the expected behavior.

## Fixture manifest (WRAP-01 / P0)
| Field | Value |
|-------|-------|
| origin | synthetic |
| source revision | none (synthetic) |
| exact config | `wrapper_path` = this fixture's `processorci_top.sv`; `files_list` = `[]`; `include_flags` = `[]`; `memory_file` = `internal/memory.hex` (default) |
| compiler / simulator | Verilator (verified 5.054) |
| memory image | `internal/memory.hex` (default signature test image) |
| expected transaction list | none (no bus cycle is ever asserted) |
| failure category | known-failing integration — `signature_missing` at stage `signature` |
| expected signature | `(0x3C, 0x5)` (never produced) |

## Files
- `processorci_top.sv` — the wrapper / `processorci_top` source (idle forever).
- `README.md` — this manifest.

## Expected validation result (`core.hdl_process.validate_wrapper_simulation`)
| Field | Expected value |
|-------|----------------|
| status | `signature_missing` |
| stage | `signature` |
| smoke_only | `False` |
| signature_found | `False` |
| transaction_validation.fully_valid | `False` |
| reason | `Simulation ran but expected signature not found` |

## Gate alignment
This is a pinned known-failing integration case: compilation and simulation succeed, but the signature gate fails because no accepted transaction targets the expected address/data pair.
