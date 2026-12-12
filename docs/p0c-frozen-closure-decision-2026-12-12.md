# Frozen P0-C closure decision, 2026-12-12

The [frozen ledger](active-phase0-1-2-4-freeze-ledger.md) defines three
acceptance conditions for P0-C. Its denominator and wording stay fixed.
**Decision: keep P0-C Open.** The new [real existing-wrapper digest
checkpoint](p0c-real-wrapper-pin-2026-12-12.md) strengthens one selected
model-free path; it does not establish the other conditions across the
supported scope.

| Frozen condition | Accepted evidence | Remaining gap |
| --- | --- | --- |
| Failed generation preserves canonical config, source RTL and known-good wrapper bytes. | Staged promotion rejects a focused validation failure without replacing known-good (`a31e82f`). Public patch/script preparation uses a disposable source copy and bubblewrap; a failing script cannot change canonical RTL or a host sentinel (`15b6e8f`). Pinned Ibex, F03x and VexRiscv validation/preparation checks preserve their measured canonical bytes (`f8f997a`, `a8dfe61`, `e366a94`). | These are bounded profiles and failure modes. An ordinary selected real-core public generation failure after candidate rendering has not been shown to preserve all three byte classes under one pinned input set. The VexRiscv public generation attempt stopped at Ollama before promotion, so it does not supply that check. |
| An existing wrapper runs through deterministic model-free `--validate`. | The public SV and VHDL routes compile and return one structured result without model inference (`b0991d5`, `4b883dc`, `37c8286`). The default-off regular-file wrapper digest rejects a wrong value before HDL and catches post-validation drift (`a241699`); one pinned matching synthetic SV invocation passed a real Verilator build/run (`a2a943c`). | The digest option pins only the wrapper, not RTL/include/image/tool bytes, and leaves a same-UID read race. Pinned real-core selected routes exist but their accepted pass level is signature smoke. Supported-case breadth and validation-input identity are incomplete. |
| Identical pinned inputs reproduce the validation result. | Two isolated synthetic SV CLI runs matched structured fields and raw trace after only temporary-path normalization (`cd01195`). Pinned VexRiscv generator outputs repeat and reach model-free signature smoke (`e366a94`); a selected Ibex public generation/validation pair matched candidate bytes and normalized result (`baf64fe`). | Repeatability is demonstrated for those exact tuples, not the declared supported set. The new wrapper-digest real checkpoint has one matching run and one intentionally mismatched preflight, not two identical matching runs. |

The passing signatures above certify a bounded compile/run and signature
observation. They do **not** certify protocol transactions, architectural
state, or ISA results; those belong to the directed P1/P4 qualifications.
P0-C may use these runs as validation-route and repeatability evidence without
silently promoting their behavioral meaning.

**Next finite check:** use the already pinned selected Ibex public overlay
tuple from the [P0-C CLI checkpoint](p0c-ibex-validate-cli-2026-12-10.json)
and [P2-C repeat](p2c-ibex-public-repeat-2026-12-12.md). In a private output
directory, seed a known-good destination, then make only the final validator
return a controlled failure after the public candidate is rendered. Hash the
canonical config and ordered 65-source closure, destination, and selected
overlay before and after. Require no promotion and no canonical-byte change;
also record the exact effective argv and stage of failure. This is a finite
failed-generation preservation check for one real selected profile, not a
general behavioral or P0-C closure claim. If that route cannot reach the
validator without additional model work, report the first unsupported stage
and retain the current decision.
