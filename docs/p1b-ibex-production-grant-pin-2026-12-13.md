# P1-B: selected Ibex grant-phase production pin

The selected RV-Bench Ibex overlay at commit
`52973ca6e1576bae9c31dc1601a1cd7b9f1a4bc9` now sends raw CORE and
DATA sink ACK to the corresponding Ibex native grant inputs. Its existing
registered ACK and data still feed native response-valid and response-data.
Only two port associations changed from the accepted historical overlay,
matching the [test-only passing diagnostic](p1b-ibex-split-phase-candidate-2026-12-13.md).
The current overlay SHA-256 is
`7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627`.

Wrapper's exact Ibex public overlay allowlist now names that digest. One
immutable historical fixture retains the original
`795a51ea66647b20ce0085e3a9958bb956b1037ac1b61a5702a548608e216021`
bytes so the previous duplicate-response negative and the test-only
correction remain reproducible. Historical JSON receipts were not rewritten.
Current live P0-C and P2-C source pins were requalified; the saved two-job
P2-C test now checks its original overlay against the historical fixture while
checking that current config and source bytes still match. Four focused pure
tests and two subtests passed, as did Python compilation and diff checks.

The prepared selected public Ibex run must still compile and execute the
current overlay and verify one real DATA read/write response with separate
images. No HDL result is inferred from the pin update. Explicit
`validation_backing=dual_separate` still rejects this overlay's conditional
last port in the raw-text role guard. P1-B remains Open; the frozen checklist
and criterion IDs are unchanged.
