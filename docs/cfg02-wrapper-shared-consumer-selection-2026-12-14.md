# CFG-02 Wrapper shared consumer selection

The later [CFG-02 Discover/Wrapper decision](/home/gabcro/Code/Processor_CI/processor_ci_configuration_contracts/docs/cfg02-discover-wrapper-closure-2026-12-14.md)
closes the gate for its exact selected consumer profiles following the owner's
deferral of Inspector, NTV and Perf migration. Historical Open statements
below record the earlier all-consumer scope; they do not imply equality for
failed or unavailable jobs.

The later [published-Ibex final-job comparison](cfg02-published-ibex-final-job-comparison-2026-12-14.md)
executes the complete Discover Wrapper stage against the pinned overlay and
matches both normalized final argv lists and outcome to the earlier flat job.
Its frozen historical final-job equality remains unavailable, and CFG-02
remains Open for the other cases documented there.
The [global consumer boundary review](cfg02-global-boundary-review-2026-12-14.md)
records the still-unavailable Inspector, NTV and Perf final jobs and the
remaining Wrapper dispositions without changing the original gate.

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
(`f960d51a…`, schema 1.0.0) has 58 base RTL files, an eight-file simulation/lint
stage, five include directories and no Wrapper execution policy. The earlier
Wrapper fixture (`74438486…`, schema 1.1.0) repeated the prepared 65-file list
and a sixth root include directory in its authored inputs. That repetition is
unnecessary: `core/hdl_process.py:process_verilog` preprocesses the selected
files with the configured `-I` directories, adds the checkout root to `-I`,
and calls `discover_verilog_dependencies` to find instantiated modules across
the checkout;
`main.py:_build_wrapper` merges and orders the resulting files. On the pinned
Ibex source, this expands the 58 base files to the same ordered 65 files as
the accepted build (ordered-list SHA-256 `c4582dee…`). This was the evidence
used to prepare Discover's complete Wrapper publication. The temporary
58-file neutral consumer path was removed when that publication became
available; the prior explicit 65-file fixture remains supported.

The dependency scan now lives in Discover's
`processor_discover.sources.verilog_dependencies` package (commit
`9747052b2ea1ad9c508aaf819f91f2de788c551f` on Discover `main`).
Wrapper's `process_verilog` imports that function after its Verilator
preprocessing pass for flat compatibility commands; the old scanner and module search were removed from
Wrapper. Wrapper pins the Discover package revision in `requirements.txt`.

Discover now publishes a separate 1.1
`published/core-config/wrapper/v1/ibex.json` with the full 65-file
`wrapper_validation` stage, six effective include directories, the selected
`PIPELINED_WISHBONE` define and Wrapper execution policy. The original
1.0 lint publication remains pinned and unchanged. Wrapper neutral generation
uses the published stage order directly and disables dependency expansion
during generation. An incomplete 58-file Wrapper stage fails admission.
Discover commit `25e03ea4a92d663c144b8074e549566544b7689f` publishes
the 65-file config at SHA-256
`abf1559d35ea892f6723ffc17fb4e58df56b5cc8f2e5e32674503d0281254a85`.
One selected Ibex generation passed the Verilator compile and runtime
signature stages while a guard made any dependency-scan call fail. It
promoted the pinned wrapper SHA-256 `7b2949d9…`.
The published document retains `design.family=ibex` without a selected
parameter value. The saved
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

The follow-up prepared-source check resolved a temporary 1.1 Ibex
`wrapper_validation` job from the published 58-file base and verified all
65 prepared source paths, the sixth effective include path, and fail-closed
rejection of a changed prepared order. A real preprocessing pass produced
the same 65-file order. One selected generated-wrapper run then passed the
Verilator compile and runtime signature stages with the prepared-list digest
`c4582deee14c2e0cc5fb1c2edff15cced03136209fee954667c156aa8b88e917`
and the pinned promoted wrapper SHA-256
`7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627`.
The temporary job was local validation evidence; Discover's published file
was not changed at that point. The subsequent Discover publication above
supersedes this temporary 58-file consumer path.
