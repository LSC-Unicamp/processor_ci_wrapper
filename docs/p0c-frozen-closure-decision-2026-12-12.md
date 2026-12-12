# Frozen P0-C closure decision, 2026-12-12

The [frozen ledger](active-phase0-1-2-4-freeze-ledger.md) defines three
acceptance conditions for P0-C. Its denominator and wording stay fixed.
**Decision: keep P0-C Open.** The new [real existing-wrapper digest
checkpoint](p0c-real-wrapper-pin-2026-12-12.md) strengthens one selected
model-free path; it does not establish the other conditions across the
supported scope.

| Frozen condition | Accepted evidence | Remaining gap |
| --- | --- | --- |
| Failed generation preserves canonical config, source RTL and known-good wrapper bytes. | Staged promotion rejects a focused validation failure without replacing known-good (`a31e82f`). Public patch/script preparation uses a disposable source copy and bubblewrap (`15b6e8f`). A later [selected Ibex failed-generation check](p0c-ibex-failed-generation-2026-12-12.md) ran real preprocessing/discovery over 65 pinned sources, reached a staged overlay candidate, injected only the final validator failure, and preserved canonical config/source/overlay and the seeded destination bytes. | These remain bounded profiles and injected failure modes. The seeded destination had an inert comment and was not independently revalidated; broader supported-case failures and actual HDL-validator failures remain unproved. |
| An existing wrapper runs through deterministic model-free `--validate`. | The public SV and VHDL routes compile and return one structured result without model inference (`b0991d5`, `4b883dc`, `37c8286`). The default-off regular-file wrapper digest rejects a wrong value before HDL and catches post-validation drift (`a241699`); one pinned matching synthetic SV invocation passed a real Verilator build/run (`a2a943c`). | The digest option pins only the wrapper, not RTL/include/image/tool bytes, and leaves a same-UID read race. Pinned real-core selected routes exist but their accepted pass level is signature smoke. Supported-case breadth and validation-input identity are incomplete. |
| Identical pinned inputs reproduce the validation result. | Two isolated synthetic SV CLI runs matched structured fields and raw trace after only temporary-path normalization (`cd01195`). Pinned VexRiscv generator outputs repeat and reach model-free signature smoke (`e366a94`); a selected Ibex public generation/validation pair matched candidate bytes and normalized result (`baf64fe`). | Repeatability is demonstrated for those exact tuples, not the declared supported set. The new wrapper-digest real checkpoint has one matching run and one intentionally mismatched preflight, not two identical matching runs. |

The passing signatures above certify a bounded compile/run and signature
observation. They do **not** certify protocol transactions, architectural
state, or ISA results; those belong to the directed P1/P4 qualifications.
P0-C may use these runs as validation-route and repeatability evidence without
silently promoting their behavioral meaning.

**Next finite check:** bind the model-free validator's source/include/image/tool identity alongside the existing wrapper digest for one selected real-core route, then repeat the identical pinned job with normalized result comparison. Preserve omitted-mode behavior and report any same-UID read race. This would advance deterministic input identity and repeatability for a selected profile without treating signature smoke as protocol validation.
