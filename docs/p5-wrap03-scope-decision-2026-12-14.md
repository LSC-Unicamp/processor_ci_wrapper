# Phase 5 / WRAP-03 owner scope decision

The owner clarified that ProcessorCI Tests workloads run in later workflow
steps and that ISA discovery belongs to Inspector. Wrapper already has a
substantial directed, protocol and real-core validation workload from its
earlier phases. Running a new ISA-specific subset solely to close Phase 5
would duplicate that work and risk reporting a wrapper or harness fault as an
unsupported instruction.

Phase 5 therefore consumes the accepted Wrapper validation receipts and
publishes their integration evidence. Its report identifies the exact
validation profile, source and wrapper bytes, effective job, image, expected
transactions, completion and timeout, commands, artifacts, status level and
first supported failure classification. A previously accepted receipt can be
referenced directly when its pins and required fields remain available; a
missing report field may justify a focused rerun of that existing profile.
There is no new ISA workload or second test manifest in Wrapper.

ProcessorCI Tests owns its workload packages, references and ISA requirements.
Inspector owns dynamic instruction/extension support discovery and timing.
Wrapper may preserve authored `march` as input provenance but cannot promote
an assumed value to confirmed ISA support. A signature or tohost observation
alone is not an ISA verdict. NTV, Inspector and Tests receive a typed reference
only after the shared report contract is reviewed, and reject stale source,
wrapper, variant or effective-job digests.

This decision changes the first open Phase 5 checklist item's scope while
preserving the four-item count and Open status. It does not reopen prior
qualification gates, claim a new behavioral result or change the thirteen
frozen P0/P1/P2/P4 gate IDs.

**Later owner approval, 2026-12-15:** v1 report/reference fields and one
existing directed-profile capture under a neutral effective job were
approved. The [Phase 5 closure](p5-wrap03-v1-handoff-closure-2026-12-15.md)
records the resulting evidence and finite handoff boundary; the original
2026-12-14 Open status above remains this decision's historical state.
