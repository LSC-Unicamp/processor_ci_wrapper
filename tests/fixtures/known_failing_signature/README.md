# known_failing_signature fixture

## Purpose
Known-failing regression fixture. A syntactically valid `processorci_top`
that compiles and simulates but never asserts a bus cycle, so the expected
signature write (address 0x3C, data 0x5) is never produced.

## Expected validation result
| Field | Expected value |
|-------|----------------|
| status | `signature_missing` |
| stage | `signature` |
| reason | `Simulation ran but expected signature not found` |

## Provenance
Explicit synthetic fixture. Exercises actual validation logic (compilation +
simulation + `_parse_signature`), not signature-only certification. This is a
behavior failure: the design runs, but does not exhibit the expected behavior.
