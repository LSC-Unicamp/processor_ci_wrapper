# Phase 5 Wrapper integration report checkpoint

This checkpoint implements a Wrapper-owned, opt-in report producer and typed
reference verifier. It reuses saved neutral validation executions; it launches
no HDL tool, workload, ISA discovery, or downstream consumer. The proposed
shared report contract in RV-Bench remains unapproved, so these references are
candidate handoffs and WRAP-03 remains open.

## Published saved executions

| Selected execution | Immutable report and reference | Evidence level | Policy and limits |
| --- | --- | --- | --- |
| Ibex, effective job `6c92490bd43f72ab1480c4d4aad039ccfb71bb26b35e0309787ed5701181257a` | [report](evidence/p5/report-e0c27ba387f1cfe056e4bb01be227f7f0d74f763aca77b67c9d0446a31cc3b30.json), [reference](evidence/p5/reference-ef1a551fc8512bb3fc961e3cb43bb09c3990abfc487368b40379e3176489b4d9.json) | Saved Verilator 5.054 signature smoke; 284 observed trace transactions, no directed workload or accepted response oracle | 65 selected RTL files, image digest and exact saved commands, 4,000 cycles and 120-second timeout |
| Ibex published Discover config, effective job `0046bdc4e99b74c8c6b6a118371efd1b1bef1295bfab74dbffb73dcbfdb842a2` | [report](evidence/p5/report-e671fa259ca3e540b3e499d976eec94f95b5b032897998482f381627fa29697b.json), [reference](evidence/p5/reference-dcb0c730516daaacaa8f086123de018235f78b624b8239019c915686d0bde3d1.json) | Saved Verilator signature smoke, no directed workload or accepted response oracle | Config is pinned relative to the explicitly selected Discover root; selected image, RTL, commands and timeout remain in the report |
| NEORV32, effective job `a20f9156a1c46d6b2c6dbd02723bb1eb64859fd0982bc3dde8fb0264feb34c72` | [report](evidence/p5/report-a49fdc6d62f27e0ead0b8f4ce61c3ae7c62616cf166bdc08a9ce58038a7f52d0.json), [reference](evidence/p5/reference-97e5674929e0859dde3a56514657aeb81fa0887f424861657c462c213a028752.json) | Saved GHDL 6.0.0 signature smoke; zero trace transactions, no directed workload or accepted response oracle | 20 selected RTL files, image digest and exact saved commands, 4,000 cycles and 120-second timeout |

Each report pins the saved receipt SHA-256, exact config, wrapper, program,
ordered RTL and include-tree hashes, source checkout revision, effective-job
digest, execution policy, command argv and return codes, projection status,
and saved transaction/directed fields. The `per_test` entry names the saved
Wrapper validation only; `tests_package_id` is null because ProcessorCI Tests
did not run here. The completion rule is the saved signature observation.
The trace paths from the old temporary runs are recorded as historical paths;
the waveform bytes were not retained in these receipts. Observed bindings,
explicit nulls and topology are explicitly unavailable in these receipts.

Both reports say `fresh_execution=false`: the selected source and input bytes
still match the saved receipts, but the current Wrapper implementation has
changed since those executions. A report must not be described as a fresh
validation of current implementation code. The publisher accepts only an
internally consistent saved result. Failures retain their first saved stage,
reason and output tails and remain `unknown` unless a separately reviewed
classification proves mapping, bus, harness/environment or core behavior.

## Handoff contract and verification

`python -m core.reporting.integration_cli publish` writes content-addressed
report and reference JSON with exclusive create. `verify` accepts an explicit
consumer name (`ntv`, `inspector`, or `tests`) and four **independently supplied**
expected identities: effective-job digest, config SHA-256, source Git revision,
and wrapper SHA-256. A config outside Wrapper requires `--config-root` in both
commands; the report records this root choice. Verification checks the reference and report IDs and bytes, saved
receipt, current selected files, source revision and include tree. Hashes prove
integrity of these bytes; they do not authenticate who supplied the expected
identity. A consumer must obtain that identity from its own selected job.
Unknown major versions and stale bytes fail closed. No downstream consumer
was modified or switched to this candidate contract.

The focused test ran all three real saved receipts and rejected changed image
bytes in a synthetic selected job, wrong expected identity and report-byte
tampering: **5 passed**. Python syntax and `git diff --check` passed. This is
report/handoff verification, not a new simulator qualification.

## Decision needed for WRAP-03 closure

The shared owner must accept a report schema and identify which existing
directed/protocol validation receipts should be promoted alongside these
three digest-linked smoke reports. Existing Phase 1/4 directed evidence is
valuable, but its saved records do not carry the same neutral effective-job
digest and selected-input closure. Joining it to these runs would invent an
identity. A focused capture of an existing directed profile may be needed
after the shared contract is chosen. Until then the first, second and fourth
Phase 5 checklist items are only partly satisfied, and no classification
matrix with independently supported failure causes can be claimed.

**Resolved later on 2026-12-15:** the owner approved v1 and the existing
NEORV32 T09 directed capture. The [closure and consumer handoff](p5-wrap03-v1-handoff-closure-2026-12-15.md)
supersedes this checkpoint's pending-decision status; this historical
checkpoint and its three smoke reports retain their original evidence level.
