# CFG-02 Wrapper shared consumer selection

`main.py --validate --neutral-core-config CORE.json` now selects the existing
shared `EffectiveJob` resolver directly. The earlier
`--validate --neutral-validation --neutral-core-config CORE.json` command
continues to work, and commands without `--neutral-core-config` retain the
flat validator. The selected route still rejects caller overrides of resolved
sources and execution policy before HDL work and returns the same pinned
`neutral_job` receipt. This changes route selection only; it does not change
the resolver, generated wrappers, legacy argv or the frozen checklist.
When a neutral document declares the shared schema's `wrapper_validation`
source stage, both public Wrapper routes select it and record that stage in
the validation receipt. Its source list, tool options and execution policy
are resolved together. A declared stage with no backend policy fails before
HDL work; older neutral documents without it continue through their prior
`validation` compatibility selection.

The shared contract's three read-only baselines were compared with the
RV-Bench **pinned** revision
`bc479527debe00bee704f16a86b2ae739114adad` extracted to a temporary
directory: 202/202 legacy projections, 28/28 catalog configs with 161
selected occurrences, and 5/5 Wrapper pre-discovery projections matched.
Using the later live RV-Bench checkout with that historical baseline caused
the legacy comparator to stop at a missing `generic_map` baseline field;
that run used the wrong corpus revision and is not a contract regression.

Global CFG-02 is still Open. Discover's published Ibex neutral document
(`f960d51a…`, schema 1.0.0) selects an eight-file simulation/lint order, five include
directories and no Wrapper execution policy. Wrapper's reviewed neutral Ibex
job (`74438486…`, schema 1.1.0) selects the 65-file validation build, six include
directories, `PIPELINED_WISHBONE`, and a bounded program/timeout policy.
These are classified consumer-stage differences, so the published document
cannot replace the Wrapper job by filename substitution. The shared schema
can represent the 65-file build in `source_sets.stages.wrapper_validation`;
the producer still needs to author and review a 1.1 document with that stage,
its tool options, include selection and execution policy before a default
switch. A pure candidate composed from the published document and the
reviewed Wrapper stage resolved to the same 65 RTL paths, tool options,
execution settings and top; its remaining effective-input difference is the
Wrapper root include directory `.`. The published document also retains
`design.family=ibex` where the Wrapper fixture omits it, without a selected
parameter value. Neither difference is silently discarded. The saved
NOEL-V/ReonV, T02x, F03x and NEORV32
comparison limits remain as recorded in the [frozen checklist](project-progress-checklist.md);
this increment does not relabel unavailable historical final-job equality as
a pass.

Focused Wrapper checks: 22 directly implicated pure tests and 5 subtests
passed with the real HDL cases deselected. One selected Verilator runtime job
and one selected GHDL source-library job then passed with
`stage=wrapper_validation`; their public receipts contain the executed
commands. A third real case remains on its previously accepted legacy
neutral-stage path. One unchanged flat `--validate` control passed
separately. `python -m py_compile main.py
core/neutral_input.py core/neutral_generation.py core/neutral_validation.py`
and `git diff --check` passed. The code uses the local shared contract
package; it does not modify the package or Discover's published core document.
