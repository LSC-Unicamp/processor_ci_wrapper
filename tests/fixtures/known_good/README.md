# known_good fixture — SYNTHETIC

## Origin / provenance
**SYNTHETIC fixture.** Explicit, model-free regression fixture. No external core commit, RTL repo, Ollama, or network access is required. It cannot count as a real core regression; it is a pinned regression case only.

## Purpose
Known-good (passing) regression fixture. A minimal `processorci_top` that performs one Wishbone-style write of `0x00000005` to address `0x0000003C` after reset, which the verification harness recognizes as the expected signature `(0x3C, 0x5)`. Because the write is emitted as an ordered accepted transaction and the run ends with the explicit `COMPLETE` marker, full transaction validation passes.

## Fixture manifest (WRAP-01 / P0)
| Field | Value |
|-------|-------|
| origin | synthetic |
| source revision | none (synthetic) |
| exact config | default: `wrapper_path` = this fixture's `processorci_top.sv`; `files_list` = `[]`; `include_flags` = `[]`; `memory_file` = `internal/memory.hex` (default) |
| compiler / simulator | Verilator (verified 5.054) |
| memory image | `internal/memory.hex` (default signature test image) |
| expected transaction list | `BUS:W,0x0000003C,0x00000005,0x00000000,<cycle>` (at least one, cycles strictly increasing), followed by `COMPLETE,<cycle>` |
| failure category | none (known-good integration) |
| expected signature | `(0x3C, 0x5)` |

## Files
- `processorci_top.sv` — the wrapper / `processorci_top` source.
- `README.md` — this manifest.

## Expected validation result (`core.hdl_process.validate_wrapper_simulation`)
| Field | Expected value |
|-------|----------------|
| status | `pass` |
| stage | `runtime` |
| smoke_only | `False` (full behavioral validation) |
| signature_found | `True` |
| transaction_validation.fully_valid | `True` |
| reason | `Full transaction validation passed: signature confirmed, ordered accepted bus transactions and explicit completion marker.` |

## Gate alignment
This is the pinned known-good case: it passes the named bus invariant (ordered accepted transactions + explicit completion) under the supported profile, and the signature hit is a full `pass`, not `smoke_pass` only.
