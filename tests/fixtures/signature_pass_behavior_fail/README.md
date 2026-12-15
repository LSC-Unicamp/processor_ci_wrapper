# signature_pass_behavior_fail fixture — SYNTHETIC

## Origin / provenance
**SYNTHETIC fixture.** Explicit, model-free regression fixture. No external core commit, RTL repo, Ollama, or network access is required. It cannot count as a real core regression; it is a pinned regression case only.

## Purpose
Signature-pass-but-behavior-fail regression fixture.

This `processorci_top` writes the EXPECTED signature (addr `0x3C`, data `0x5`) after
reset, so `_parse_signature` recognizes the expected signature `(0x3C, 0x5)` and
reports `signature_found=True`. It ALSO performs an additional WRONG/unexpected bus
transaction — a second write to addr `0x3C` with the wrong data `0x00000009`.

The intent is that a signature pass does NOT imply clean behavior: the design emits
the expected signature yet also performs a wrong transaction. However, the current
validator has NO expected-transaction oracle (it only checks trace-level
consistency: ordered cycles + end-of-sim marker), so it cannot turn the wrong
transaction into a behavioral fail. Any signature success is reported as smoke-only
(`pass`, smoke_only=True). Hence this fixture is **behavior-unqualified**: the
signature passes, but the additional wrong transaction means the behavior must not
be trusted, and no behavioral pass/failure is asserted.

This guards against regressions where a signature pass is mistaken for a full
behavioral pass.

## Fixture manifest (WRAP-01 / P0)
| Field | Value |
|-------|-------|
| origin | synthetic |
| source revision | none (synthetic) |
| exact config | `wrapper_path` = this fixture's `processorci_top.sv`; `files_list` = `[]`; `include_flags` = `[]`; `memory_file` = `internal/memory.hex` (default) |
| compiler / simulator | Verilator (verified 5.054) |
| memory image | `internal/memory.hex` (default signature test image) |
| expected transaction list | `BUS:W,0x0000003C,0x00000005,0x00000000,<cycle>` (expected signature), followed by `BUS:W,0x0000003C,0x00000009,0x00000000,<cycle>` (additional wrong transaction at the target address), cycles strictly increasing, followed by `END_OF_SIM,<cycle>` |
| failure category | known-failing integration — behavior-unqualified: signature passes, wrong transaction present, no behavioral oracle |
| expected signature | `(0x3C, 0x5)` — produced (in addition to a wrong transaction) |

## Files
- `processorci_top.sv` — the wrapper / `processorci_top` source (writes the expected signature `0x3C,0x5` plus an additional wrong transaction `0x3C,0x9`).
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
| stdout evidence | contains `0000003C` and `00000005` (expected signature) AND `00000009` (additional wrong transaction) |

## Gate alignment
This is the pinned "signature pass hides a fault" case: the expected signature is
produced (so `_parse_signature` hits), yet an additional wrong/unexpected bus
transaction is also emitted. The current validator reports smoke-only `pass`
because there is no expected-transaction oracle; no behavioral pass/failure is
asserted. This fixture is NOT a behavioral pass and must not be treated as one.
