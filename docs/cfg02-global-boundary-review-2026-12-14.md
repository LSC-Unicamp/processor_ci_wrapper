# CFG-02 global comparison boundary — 2026-12-14

The later [approved Discover/Wrapper scope decision](/home/gabcro/Code/Processor_CI/processor_ci_configuration_contracts/docs/cfg02-discover-wrapper-closure-2026-12-14.md)
closes CFG-02 for exact selected profiles. The all-consumer Open statement
below is the pre-decision boundary and remains useful for the deferred
Inspector, NTV and Perf refactors.

The original [CFG-01 API decision](/home/gabcro/Code/Processor_CI/coordination/cfg01-api-decision.md)
requires the 202-case legacy projection and representative final consumer
comparisons before a global CFG-02 production switch. Differences require a
named classification and owner review; unavailable execution is not equality.
The 202/202 legacy projections, 28/28 catalog configurations and five/five
Wrapper pre-discovery projections have already matched their pinned baselines.
They are input projections, not final-job execution.

| Consumer/profile | Final-job evidence | Remaining global comparison boundary |
| --- | --- | --- |
| Discover/RV-Bench Ibex lint | Eight selected simulation RTL files, native/Discover argv and cwd, Verilator 5.054 and successful outcomes match at the pinned lint stage. This stage differs intentionally from Wrapper validation. | No same-job gap for this selected lint profile; it does not authorize other consumers. |
| Wrapper Ibex validation | The [published 65-file current job](cfg02-published-ibex-final-job-comparison-2026-12-14.md) and an executed earlier flat same-wrapper job agree on ordered sources, six includes, policy, normalized final argv and signature-smoke outcome. | The frozen five-case capture had no mapped final job, so historical final-job equality is unavailable. The selected generated Ibex wrapper has a different artifact digest, separately classified. |
| Wrapper F03x and NEORV32 | Current selected neutral and prior selected typed/generated jobs have equal source, wrapper and normalized executed final commands and smoke outcomes at their pinned profiles. | F03x has no executed frozen mapped job. NEORV32 has intentional historical library/command drift and absent authored generic/connection selections. Neither is historical equality. |
| Wrapper T02x | Frozen/current `--latches` commands reproduce the same compiler failure. The corrected typed generic job imports/elaborates and times out without signature. | The authored `clock_en_i` constant conflicts with generated binding; present-null outputs lack an accepted public value/unused rule. A passing source-faithful selected job remains unavailable. |
| Wrapper NOEL-V/ReonV | The ordered 108/109 file-library selections are pinned. Frozen `work`/old-GHDL jobs fail compilation; current per-file-library jobs import/elaborate and time out. | Intentional compiler/library and job drift is classified, without equal passing final jobs or a generic GRLIB response profile. |
| Inspector Ibex | The accepted [capture](/home/gabcro/Code/Processor_CI/processor_ci_discover/docs/evidence/cfg02-ibex/inspector-capture.md) records 62 prepared inputs and a Cocotb Verilator dry-run command. | No executed frontend or paired neutral final job. The capture cannot establish command/outcome equality. |
| NTV Ibex | The accepted [capture](/home/gabcro/Code/Processor_CI/processor_ci_discover/docs/evidence/cfg02-ibex/ntv-capture.md) selects the eight `sim_files`. | Neither `overlay/ibex/ntv` nor `work/ibex/ntv` has the required bundle. The current environment also lacks Python `elftools`; no prepared or executed final job exists. A nested archival copy is outside the selected paths. |
| Perf Ibex | The accepted [capture](/home/gabcro/Code/Processor_CI/processor_ci_discover/docs/evidence/cfg02-ibex/perf-capture.md) records selected ASIC/FPGA generated jobs and intercepted calls. | The saved 5A comparison covers config reads, not the same caller branch or executed final jobs. No actual synthesis frontend result is captured; `synlig`, `yosys` and `openroad` are absent from the current PATH. Technology and mode are caller choices. |

The original all-consumer CFG-02 gate is **Open**. Closing it as written
requires matching prepared/final jobs for every relevant production consumer
or a reviewed narrower support set that excludes unavailable paths. The
historical five-case API-only captures cannot be turned into executed final
jobs retroactively. A finite supported-consumer closure would be a scope
decision, not an inference from missing artifacts or a relaxation of an
existing failed run.

This source and artifact review changed no consumer, test, config, source
tree, command or frozen checklist item. The current NTV bundle path and
tool availability were rechecked locally on 2026-12-14; the accepted saved
captures retain their own pinned revisions and input hashes.
