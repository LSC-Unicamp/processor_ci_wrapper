# known_failing_compile fixture — SYNTHETIC

## Origin / provenance
**SYNTHETIC fixture.** Explicit, model-free regression fixture. No external core commit, RTL repo, Ollama, or network access is required. It cannot count as a real core regression; it is a pinned regression case only.

## Purpose
Known-failing regression fixture. Deliberately malformed SystemVerilog (module header never closed / unterminated construct) so Verilator fails during compilation. Exercises the compile-error branch of the real validation logic.

## Fixture manifest (WRAP-01 / P0)
| Field | Value |
|-------|-------|
| origin | synthetic |
| source revision | none (synthetic) |
| exact config | `wrapper_path` = this fixture's `processorci_top.sv`; `files_list` = `[]`; `include_flags` = `[]`; `memory_file` = `internal/memory.hex` (default) |
| compiler / simulator | Verilator (verified 5.054) |
| memory image | `internal/memory.hex` (not reached; compile fails first) |
| expected transaction list | none (compilation fails before simulation) |
| failure category | known-failing integration — `compile_error` at stage `compile` |
| expected signature | none (not reached) |

## Files
- `processorci_top.sv` — intentionally invalid wrapper source.
- `README.md` — this manifest.

## Expected validation result (`core.hdl_process.validate_wrapper_simulation`)
| Field | Expected value |
|-------|----------------|
| status | `compile_error` |
| stage | `compile` |
| reason | non-empty Verilator diagnostic |
| command | non-empty list (the Verilator command) |

## Gate alignment
This is a pinned known-failing integration case: the harness reports a non-empty compile diagnostic before any simulation or signature evaluation occurs.
