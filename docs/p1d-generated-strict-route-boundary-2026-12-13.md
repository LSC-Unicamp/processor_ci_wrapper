# P1-D generated strict-label boundary

The public CLI parses `--simulation-mode` for both routes but only its
`--validate` route forwarded the value to `validate_wrapper_simulation`.
Generation calls `_validate_staged_wrapper` through all selected overlay,
typed and generated branches. That calls `simulate_to_check`, which has no
simulation-mode parameter and invokes the validator with its compatibility
default. Before this correction, `main.py -p NAME -P SOURCE --simulation-mode
strict` therefore ran a compatibility validation while appearing to request
strict. Compatibility's built-in SV compile argv includes `--no-assert`,
`--bbox-unsup`, `-Wno-fatal`, the four historical defines, and many warning
suppressions. This was a public strict-label correctness defect under the
original Phase 1 §1D strict/compatibility distinction.

Generation now rejects the explicit strict selection before `build_wrapper`
or build work. Omitted and explicit compatibility keep their existing route;
direct `--validate --simulation-mode strict` keeps its supported strict SV
and narrow VHDL profiles. One focused pure route test checks rejection before
the build call and explicit compatibility forwarding; the directly
implicated CLI and VHDL kwargs tests passed `4 passed, 5 subtests passed`.
Python syntax and staged diff checks passed. No model, HDL tool or simulator
ran for this correction.

## Effective-job source audit

| Source | Actual route and limit |
| --- | --- |
| Public direct validation | `main.py --validate` forwards caller `--extra-flag` and `--include-dir` arguments, VHDL options, mode and optional exact strict warning reasons. `core/hdl_process.py` checks strict caller controls before creating a build directory; its SV command uses filtered built-ins plus caller flags, bundled harness files, wrapper include path, C++ flags, and selected second-memory defines. Its runtime uses the compiled executable and the memory-image plusarg. |
| Public generation | Flat config `extra_flags`, `simulation_extra_flags`, include directories, source and library/generic fields enter `_build_wrapper`. `process_verilog` preprocesses under fixed `SYNTHESIS`, `SYNTH`, `EN_EXCEPT`, `EN_RVZICSR`, `SIMULATION`, `-Wno-fatal` and selected warning waivers before generation. VHDL conversion consumes authored flags. Staged validation passes config-derived flags through `simulate_to_check`, which is compatibility only. The new CLI guard prevents a strict label on this route; it does not make generation strict. |
| Per-test API | `run_per_test_validation` gives each case a private image and build path and forwards a selected mode, but exposes no `strict_warning_waivers` map. A strict per-test SV call with caller `-Wno-*` therefore fails closed at the validator until an exact per-case reason route is supplied. |
| Selected real jobs | CV32E40S flat config has no caller flags; its existing ACT and the new small-program pair ran compatibility. Ibex selects `-DPIPELINED_WISHBONE` in `simulation_extra_flags`; its source-level effect is not a general strict waiver. NEORV32 selects work library `neorv32`; the paired GHDL job is outside the current strict VHDL default-library profile. F03x selects `-frelaxed`, `-Wno-hide`, `-fsynopsys`, `--latches` and `PIPELINED_WISHBONE` translation. NOEL-V uses `-Wno-hide`, VHDL `93c` and work library `gaisler`; these also remain compatibility jobs. |

The direct strict API rejects exact caller assertion-disable, blackbox,
global warning-fatality, response-file, split-define and four historical
macro controls. The exact warning map records reasons but does not establish
that each reason is safe for external RTL. The built-in SV harness still uses
required `-DSIMULATION` and, when selected, second-memory structural defines;
their source effects and any arbitrary caller macro require the pinned
source-specific review called for by §1D. No generated-wrapper strict
execution, strict real-core pair, general ISA result, or broader VHDL strict
profile follows from the small matched-core comparison. P1-D and M1 remain
Open under the frozen criteria; no checklist or ledger row was changed.
