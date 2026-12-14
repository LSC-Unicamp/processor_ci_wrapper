# CFG-02 published Ibex final-job comparison — 2026-12-14

One current public `--validate` job consumed Discover's published
`wrapper_validation` document directly, using the same pinned original Ibex
overlay as the [earlier executed flat final job](cfg02-wrapper-ibex-main-actual-job.json).
The [raw current JSON receipt](cfg02-ibex-published-final-job-2026-12-14.json)
has SHA-256 `2df35eb84a37ae2f494be88293857f1112d78972813c9d3a7617571da107754c`.
The published neutral file has SHA-256
`abf1559d35ea892f6723ffc17fb4e58df56b5cc8f2e5e32674503d0281254a85`.

Command, from the clean Wrapper branch after the finite M2/WRAP-01 closure:

```sh
python main.py --validate -p ibex \
  --wrapper-path tests/fixtures/p1b_ibex_original_overlay.sv \
  --neutral-core-config /home/gabcro/Code/Processor_CI/processor_ci_discover/published/core-config/wrapper/v1/ibex.json \
  --processor-path /home/gabcro/Code/Processor_CI/RV-Bench/cores/ibex
```

The public job returned status `pass`, stage `runtime`, signature found and
`smoke_only=true`. Its Verilator compile and run returned `[0, 0]` in 9.17 s
wall time at 374,800 KiB peak process RSS. The receipt records the source
revision, selected wrapper and program digests, all 65 ordered RTL digests,
six include paths, effective policy, selected commands and their return codes.
The saved published job and the earlier executed neutral validation have
equal source-list digest, RTL and include digests, program images and execution
settings. Their core/effective-job digests differ because the neutral
publication document changed; they are not treated as equal document bytes.

The focused [saved-receipt comparison](../tests/test_wrap02_neutral_generated_real_receipts.py)
checks the current published config SHA, every selected source path, those
job inputs and both executed argv lists against the earlier flat job. After
normalizing only disposable build paths, wrapper path and checkout roots,
the argv lists are byte-for-byte equal (122 compile tokens and two run tokens),
and both jobs have the same pass outcome. Two directly implicated pure cases
passed, with syntax and diff checks clean.

This resolves the **selected same-wrapper Ibex final-job comparison** for the
published Wrapper stage. The frozen five-case baseline was an intercepted
pre-discovery API capture and contains no executed mapped final Ibex job;
historical final-job equality remains unavailable. Ibex's selected generated
overlay is a different wrapper artifact and retains its separately classified
drift. This result is signature smoke, not protocol or ISA qualification.

## Remaining CFG-02 dispositions

| Case | Current comparison boundary |
| --- | --- |
| F03x | The selected neutral generated wrapper, nine ordered VHDL sources, generics, all three executed GHDL argv lists and signature outcome match its earlier selected typed job. No executed frozen mapped final job exists for historical equality. |
| NEORV32 | The selected neutral generated wrapper, 20 source digests, libraries, 47 selected generic actuals, four executed GHDL argv lists and signature outcome match its earlier selected job. The frozen three-command `work` import and current four-command `neorv32`/`work` split differ intentionally; historical executable equality is unavailable. The authored flat generic/connection gap remains. |
| T02x | The frozen/current `--latches` final argv and failure are equal, while the typed flag-to-generic translation changes the job and reaches a runtime timeout without signature. Authored `clock_en_i` and present-null output semantics need a reviewed source-faithful binding before a passing selected job can be compared. |
| NOEL-V and ReonV | Frozen GHDL jobs fail compilation; explicit-overlay current jobs compile and time out. This is intentional mapped-job drift, with no equal passing final-job claim. Generic GRLIB mapping and response behavior remain unresolved. |

The [shared-consumer checkpoint](cfg02-wrapper-shared-consumer-selection-2026-12-14.md)
records the 202/202 legacy projection comparison and the current public
selection rules. CFG-02 remains **Open** for the remaining final-job and
cross-consumer dispositions above. No frozen acceptance clause or checklist
item was added.
