# known_good fixture

## Purpose
Known-good (passing) regression fixture. A minimal `processorci_top` that
performs one Wishbone-style write of `0x00000005` to address `0x0000003C`
after reset, which the verification harness recognizes as the expected
signature `(0x3C, 0x5)`.

## Files
- `processorci_top.sv` — the wrapper / `processorci_top` source.

## Expected validation result (from `core.hdl_process.validate_wrapper_simulation`)
| Field | Expected value |
|-------|----------------|
| status | `pass` |
| stage | `runtime` |
| reason | `Expected signature found` |

## Provenance
This is an explicit synthetic fixture (no external core commit or RTL repo is
required). It is independent of Ollama/network access and exercises the actual
validation logic: Verilator compilation, simulation execution, and
`_parse_signature` (full address + data match).
