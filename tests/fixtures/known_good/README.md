# known_good fixture — SYNTHETIC

## Origin / provenance
**SYNTHETIC fixture.** Explicit, model-free regression fixture. No external core commit, RTL repo, Ollama, or network access is required. It cannot count as a real core regression; it is a pinned regression case only.

## Purpose
Signature-smoke regression fixture (behavior-unqualified). A minimal `processorci_top` that performs one Wishbone-style write of `0x00000005` to address `0x0000003C` after reset, which the verification harness recognizes as the expected signature `(0x3C, 0x5)`.

This fixture confirms that the wrapper produces the expected signature, but there is NO expected-transaction/behavioral oracle in the validation logic: the validator only checks trace-level consistency (ordered cycles + end-of-sim marker) and treats any signature success as smoke-only. Hence `known_good` is a signature-smoke example only — it is NOT a full behavioral pass, and no behavioral pass/failure is asserted.

## Fixture manifest (WRAP-01 / P0)
| Field | Value |
|-------|-------|
| origin | synthetic |
| source revision | none (synthetic) |
| exact config | default: `wrapper_path` = this fixture's `processorci_top.sv`; `files_list` = `[]`; `include_flags` = `[]`; `memory_file` = `internal/memory.hex` (default) |
| compiler / simulator | Verilator (verified 5.054) |
| memory image | `internal/memory.hex` (default signature test image) |
| expected transaction list | `BUS:W,0x0000003C,0x00000005,0x00000000,<cycle>` (at least one, cycles strictly increasing), followed by `END_OF_SIM,<cycle>` |
| failure category | none (known-good signature-smoke integration) |
| expected signature | `(0x3C, 0x5)` |

## Files
- `processorci_top.sv` — the wrapper / `processorci_top` source.
- `README.md` — this manifest.

## Expected validation result (`core.hdl_process.validate_wrapper_simulation`)
| Field | Expected value |
|-------|----------------|
| status | `pass` |
| stage | `runtime` |
| smoke_only | `True` (signature-smoke; not a full behavioral pass) |
| signature_found | `True` |
| transaction_validation.trace_consistent | `True` (ordered cycles + end-of-sim marker; trace-level evidence only) |
| reason | contains `Signature found (smoke-only/signature-only)` and `not protocol validation` |

## Gate alignment
This is the pinned known-good signature-smoke case: it produces the expected
signature `(0x3C, 0x5)`, but because the validator has no behavioral oracle it is
reported smoke-only. It is NOT a full behavioral pass and must not be treated as
one.
