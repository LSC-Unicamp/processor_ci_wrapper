# P0-B legacy route defaults and load boundary

Foundation `73b26a4`. The opt-in `wrapper-flat-compatibility/v1` projection now includes a machine-readable `wrapper-flat-route-defaults/v1` record. The record separates **route defaults actually selected by source** from absent core electrical facts. It changes no `main.py` command, generated wrapper, flat JSON, or frozen checklist/ledger.

## Source-grounded defaults

| Area | Current flat generation or validator behavior | Scope limit |
| --- | --- | --- |
| Selected source list | A truthy `files` wins, otherwise a truthy `sim_files`, otherwise `[]`; source order remains an authored input. | This is the generator's selection before later discovery/order processing. |
| Interface | For SV, presence of `interface_sv` selects it even if null; otherwise `interface`. VHDL selects `interface`. A missing selected key permits at most three model extraction attempts; an authored null or malformed object reports a field error. | It does not manufacture a typed `InterfaceSpec`. |
| Connections | SV uses present `connections_sv`, else `connections`; VHDL uses `connections`. A missing or null selected map permits up to three model attempts. Authored null entries inside a map remain null and are not tie-offs. | A valid legacy expression is not automatically an identity `ConnectionPlan`. |
| Second interface | Authored nested `memory_interface=Dual` selects the generator's second-interface branch; `Single` selects false. Root `two_memory` is preserved as legacy metadata and does not choose that branch. | No physical RAM count follows from either field. |
| Simulation policy | Generated validation does not pass `simulation_mode`, so `validate_wrapper_simulation` uses `compatibility`. The model-free `--validate` CLI also defaults to `compatibility` and `--second-memory` false. | `--validate` does not read a flat core config; its second-memory switch is independent of `two_memory`. |
| VHDL standard | The validator defaults to GHDL `08`. Generated VHDL forwards authored `language_version` only when the selected source list has library-tagged entries; otherwise it keeps the validator default even if `language_version` is present. | A future authored override or selected tagged source changes the effective choice. |
| Bundled responder | The selected SV harness supplies `MEMORY_SIZE=4096`; `Memory` defaults to 32-bit data, zero ACK delay, strict address checks off, seed zero and reset cancellation off. The VHDL harness uses 32-bit data and `MEMORY_SIZE=4096`; the VHDL responder has no delay, strict, seed or cancellation parameter. | These are responder/harness defaults conditional on selected flags, macros and opt-ins. They do not establish any core's reset polarity, endianness, address unit or completion contract. |

The projected route record makes those choices explicit for each input, including whether a VHDL standard came from an authored tagged-source override or the validator default. It retains all original field states and reports unsupported core electrical meaning rather than assigning classic responder defaults to an arbitrary processor.

## Exact old and current file check

At RV-Bench revision `bc479527debe00bee704f16a86b2ae739114adad`, the five historical files have SHA-256 pins listed in [the inventory](p0b-old-config-compatibility-2026-12-13.json). I fetched those **exact historical bytes** with `git show`, parsed them with `json.loads`, then called the current public `main.build_wrapper` on a temporary config directory while replacing only its first post-load generation preflight with a stop marker. Every historical file and every corresponding current workspace file reached that marker after the public loader's `json.load`. This is a **parse and first-preflight check**, not a completed generation, HDL compile or validation.

| Case | Historical selected list | Selected interface | Generated second-interface branch | Historical and current bytes | Generation after parse |
| --- | --- | --- | --- | --- | --- |
| Ibex | `files`, 58 entries | absent | unresolved until inference | same | model inference required |
| NEORV32 | `files`, 20 entries | authored `Custom`/`Dual` | true despite `two_memory=false` | different | direct v1 electrical admission unsupported |
| VexRiscv minimal | `files`, 1 entry | absent | unresolved until inference | same | model inference required |
| F03x | `files`, 9 entries | authored `Custom`/`Dual` | true despite `two_memory=false` | same | direct v1 electrical admission unsupported |
| T02x | `files`, 7 entries | authored `Custom`/`Dual` | true despite `two_memory=false` | different | three authored null outputs retained; direct v1 electrical admission unsupported |

All three VHDL historical cases author `language_version=08`, but their selected entries are untagged, so generation does not forward that field and the validator selects its `08` default. The historical SV cases have no VHDL standard. None of the five historical `extra_flags` or `simulation_extra_flags` names a bundled Memory delay/seed/cancellation override; this does not prove complete effective compile argv or runtime behavior.

## Original P0-B acceptance assessment

1. The named `InterfaceSpec`, `ConnectionPlan` and `ValidationReport` contracts are versioned; the flat and route-default projections are separately versioned Wrapper-local records. This clause is met locally.
2. The allowed synthetic classic SV ports, clock, address, lane mask and controller behavior are documented and bounded in the [electrical decision](p0b-electrical-compatibility-decision-2026-12-13.md); Custom/VHDL and selected AXI4-like electrical meaning remain explicitly unsupported by that direct P0 profile. Closure depends on whether the original Phase 0 scope accepts that supported-profile boundary; this checkpoint makes no universal electrical claim.
3. Old flat files **load through the current public loader to first preflight**, preserve omitted/null states, and have explicit route defaults. Full generation and executable compatibility for all five are not established here. If “old configs still load” requires completed generation rather than parse/route acceptance, this clause remains open, especially for model-dependent Ibex/VexRiscv and the Custom/VHDL paths.

The original Phase 0 acceptance does not require shared integration-report approval; that is a later WRAP-03 handoff. No P0-B closure is asserted by this checkpoint alone.

Source pins, SHA-256 prefixes: `main.py` `87439c62`, `core/hdl_process.py` `3d2dbf3a`, `internal/memory.sv` `eb742c59`, `internal/memory.vhd` `a476936d`, `internal/verification_top.sv` `3b86c2f1`, `internal/verification_top.vhd` `08b9ce18`, historical audit `c8478658`. The focused pure projection tests, syntax and diff checks are the only automated tests in this slice.
