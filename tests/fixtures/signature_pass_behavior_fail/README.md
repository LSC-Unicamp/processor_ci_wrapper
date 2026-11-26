# signature_pass_behavior_fail fixture — SYNTHETIC

## Origin / provenance
**SYNTHETIC fixture.** Explicit, model-free regression fixture. No external core commit, RTL repo, Ollama, or network access is required. It cannot count as a real core regression; it is a pinned regression case only.

## Purpose
Signature-pass-but-behavior-fail regression fixture.

A `processorci_top` that writes to the target address (`0x3C`) after reset, but with the WRONG data (`0x00000009` instead of the expected `0x00000005`). Because the address matches, a naive signature-only certification (scanning output for the address `0x3C`) would report this as passing — this is where a signature pass hides a fault. The real validation logic, `_parse_signature`, requires BOTH the address (`0x3C`) AND the data (`0x5`) to match `EXPECTED_SIGNATURE == (0x3C, 0x5)`, so `signature_found` is `False` and the result is `signature_missing` at stage `signature`.

This guards against regressions where a wrapper appears to pass a superficial signature check but fails the actual validation — it exercises actual validation logic, not signature-only certification.

## Fixture manifest (WRAP-01 / P0)
| Field | Value |
|-------|-------|
| origin | synthetic |
| source revision | none (synthetic) |
| exact config | `wrapper_path` = this fixture's `processorci_top.sv`; `files_list` = `[]`; `include_flags` = `[]`; `memory_file` = `internal/memory.hex` (default) |
| compiler / simulator | Verilator (verified 5.054) |
| memory image | `internal/memory.hex` (default signature test image) |
| expected transaction list | `BUS:W,0x0000003C,0x00000009,0x00000000,<cycle>` (address matches target, data is wrong), followed by `COMPLETE,<cycle>` |
| failure category | known-failing integration — `signature_missing` at stage `signature` (signature-pass hides a fault) |
| expected signature | `(0x3C, 0x5)` — NOT produced (data is `0x9`, not `0x5`) |

## Files
- `processorci_top.sv` — the wrapper / `processorci_top` source (writes addr `0x3C` with data `0x9`).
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
| stdout evidence | contains `0000003C` (address present — naive scan would pass) and `00000009` (wrong data), does NOT contain `00000005` |

## Gate alignment
This is the pinned "signature pass hides a fault" case: a naive address-only scan reports a signature pass, but the real `_parse_signature` (full address + data match) fails. The test asserts both that the address `0000003C` is present (proving the harness emitted the write) and that `00000005` is absent (proving the behavior fault), so the result is `signature_missing`, not a behavioral pass.
