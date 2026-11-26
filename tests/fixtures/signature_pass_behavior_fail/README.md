# signature_pass_behavior_fail fixture

## Purpose
Signature-pass-but-behavior-fail regression fixture.

A `processorci_top` that writes to the target address (0x3C) after reset, but
with the wrong data (0x00000009 instead of the expected 0x00000005). Because
the address matches, a naive signature-only certification (scanning output for
the address 0x3C) would report this as passing. The real validation logic
(`_parse_signature`) requires BOTH address and data to match
`EXPECTED_SIGNATURE == (0x3C, 0x5)`, so it reports status
`signature_missing` at stage `signature`.

## Expected validation result
| Field | Expected value |
|-------|----------------|
| status | `signature_missing` |
| stage | `signature` |
| reason | `Simulation ran but expected signature not found` |

## What this guards against
A regression where a wrapper passes a superficial signature scan (address
present) but fails the actual validation (full address + data match). This
fixture ensures tests exercise actual validation logic, not signature-only
certification.

## Provenance
Explicit synthetic fixture; independent of external repos/network.
