# Wrapper work coordination

## Resumption and model routing — 2026-12-10

**Supervisor ownership correction (2026-12-10).** The user assigned a
three-level hierarchy: main `gpt-6-sol` High coordinator → dedicated Wrapper
`gpt-6-sol` High supervisor → bounded implementation workers. This Wrapper
supervisor owns source investigation, exact ticket design, worker dispatch,
diff review, focused validation, serial integration, and Wrapper-local
roadmap/checklist evidence. The main coordinator owns shared ProcessorCI
contract decisions and cross-tool coordination. The two Qwen 4 dispatches
below were launched by the main coordinator before this correction. Their
results remain isolated in their existing child worktrees; the Wrapper
supervisor will review and either integrate or reject them, without duplicate
assignments. Their ORCA Run `run_5433fbe16615` is root-owned, so the main
coordinator forwards completion mail if this supervisor cannot access it.
Future Wrapper workers use a separate Wrapper-supervisor-owned Run and remain
within the five-active-Qwen-worker cap across both Runs. Production continues
to use legacy flat input pending the frozen CFG-02 comparison gate.
The supervisor's Run is `run_e105b9c044ae`, bound to retained Wrapper
terminal `term_57ccdd3f-1656-4a34-ac32-bb3ae9db6cfb`. It was created
without changing the main coordinator's binding to the inherited Run.

The user resumed the frozen Wrapper roadmap and selected OpenCode
`ic-qwen4/qwen4-35b-a3b` for bounded implementation, with at most five Qwen 4
workers active concurrently. This supersedes earlier Gemma and Nemotron
worker choices; their accepted implementation evidence remains valid. The
supervisor retains the scope freeze, focused testing budget, serial
review/integration, and event-driven ORCA completion rules. The shared
`core-config/v1` revision `1.1.0` is the target standard across ProcessorCI;
the Wrapper flat-input production path requires a reviewed CFG-02 migration.

The local OpenCode model list exposes that exact Qwen 4 ID with 131,072-token
context. Its request body was set to `enable_thinking=true`, and an
authenticated bounded probe returned a visible thinking block and `READY`.
The dedicated ORCA Run is `run_5433fbe16615`; no active workers were found in
the previous Wrapper or newly created Run before dispatch. Two separate clean
children were created from accepted `d41b737`, staying below the five-worker
cap:

- `task_bbd597200b87` / `ctx_af1d13b18830`: medium-risk WRAP-02/CFG-02
  read-only neutral effective-job input projection in
  `core/neutral_input.py` and one synthetic focused test file. It must not
  switch production `main.py` or claim CFG-02 equality.
- `task_6a479cd2a16b` / `ctx_73afbc5ea3ad`: high-risk WRAP-01 opt-in
  deterministic delayed ACK memory responder in `internal/memory.sv` and one
  real Verilator test file. Default zero-delay behavior must remain intact;
  harness selection and M1 qualification remain separate.

Both dispatch receipts confirmed `agent=opencode`,
`model=ic-qwen4/qwen4-35b-a3b`, and `state=ready`. The supervisor will review
the isolated diffs, run focused validation only where needed, and integrate
accepted changes serially. At dispatch, no child result was accepted yet;
the subsequent acceptance is recorded below.

## WRAP-02 / CFG-02 neutral input projection accepted — 2026-12-10

The inherited Qwen 4 child `task_bbd597200b87` / `ctx_af1d13b18830`
completed at `73fb794`. The Wrapper supervisor reviewed both allowed files
against the shared `load_core`/`resolve_job` API and accepted the change
serially as `ee66d0b`. `core/neutral_input.py` reads one authored JSON
document, passes it to the shared resolver with `consumer="wrapper"`, and
returns the immutable effective job plus a detached projection with the
specified eighteen keys. Resolved VHDL libraries stay paired with ordered
RTL paths; selected values, source provenance and digests are retained;
defines and frontend flags remain distinct. Flat and missing-source inputs
raise typed errors. The source, catalog and defaults are not mutated.

Medium-risk focused integration validation at `ee66d0b`:
`PYTHONPATH=/home/gabcro/Code/Processor_CI/processor_ci_configuration_contracts/src:. python -m unittest discover -s tests -p 'test_neutral_input.py' -q`
exited 0 with three synthetic cases; `python -m py_compile core/neutral_input.py`
and `git diff --check` exited 0. No full suite or real HDL run was warranted.
This is a pure shadow-input prerequisite. Production `main.py` still reads
legacy flat configs. Pinned neutral/legacy source, flags, generics, library,
final argv and behavioral equality remain open under the existing CFG-02 gate.

## WRAP-01 / M1 delayed memory capability accepted — 2026-12-10

The inherited Qwen 4 child `task_6a479cd2a16b` / `ctx_73afbc5ea3ad`
committed `b9e92be` in its isolated worktree. The supervisor reviewed its
two-file diff and cherry-picked it as `a760879`. The default zero-delay
generate branch retains the original combinational ACK/read and synchronous
byte-masked write logic. The opt-in positive-delay branch captures one
classic Wishbone request, asserts ACK immediately before the defined
completion edge, performs a write at that edge only, and cancels a withdrawn
request. The harness does not select this parameter yet.

Independent review found a concrete cancellation defect: with countdown at
one, withdrawing `cyc_i` or `stb_i` before the completion edge left ACK high
on an idle bus until that edge. Moving the synthetic cancellation case into
the final wait cycle made the focused real-Verilator test fail with an extra
ACK at edge 62. The supervisor gated the delayed ACK by both request control
signals and accepted the correction as `bb23992`. The same four-test command
`python -m unittest discover -s tests -p 'test_memory_response_delay.py' -q`
then exited 0 in 9.926 s; `git diff --check` exited 0. No broader RTL suite
was warranted. This is a high-risk responder capability increment, not
selected production behavior or a variable-latency/split-port protocol pass.
The existing M1 and Phase 1 requirements remain open.

## WRAP-01 / M1 SV delayed memory harness accepted — 2026-12-10

Under the dedicated Wrapper Run `run_e105b9c044ae`, Qwen 4 worker
`task_ce1dc000029f` / `ctx_721c90e55e39` completed at `d415ba4`. Verilator
reproduced a default-build regression in that commit. The existing no-ACK
fixture's Memory has no `ACK_DELAY_CYCLES` parameter, and the harness passed
it unconditionally. Accepted `cf30f3d` passes the parameter to each harness
Memory instance only when `WRAPPER_MEMORY_ACK_DELAY_CYCLES` is defined.
The real internal Memory supplies its own zero-delay default. The delayed
split-port test observes stable requests on cycles 12 and 14 and exactly one
completion per port on cycle 16, with one selected `data_mem` accepted event.

- `python -m unittest discover -s tests -p test_accepted_bus_trace.py -q`:
  seven real Verilator fixtures passed, including default and delayed paths.
- `python -m unittest discover -s tests -p test_memory_response_delay.py -q`:
  four real Verilator responder tests passed.
- The pinned real ibex job reproduced the saved config/source/wrapper
  digests, ordered preprocessing and final inputs, exact normalized argv
  and cwd, return codes and signature-smoke result. The old Discover
  evidence checkout was absent, so the probe read its committed comparison
  blob `df4c5d844a233686e04ae3b6f248be16faa32412` through a disposable root.
- The live legacy regeneration test's VexRiscv disposition differs because
  the checkout contains ignored generated `VexRiscv.v`. All five frozen
  dispositions reproduced with a disposable checkout at the pinned
  VexRiscv revision. The three neutral v1.1 projection tests also passed.

The worker's terminal was released and its clean child worktree removed
via ORCA. Branch `gabcro/wrapper-memory-harness-qwen4` retains `d415ba4`.
This accepts split-port trace evidence for the SV harness. The remaining
variable-latency profile, broader M1 and CFG-02 migration gates stay open.

## WRAP-01 / M1 consecutive masked transactions accepted — 2026-12-10

Accepted `dc2751c` adds one test variant of the pinned synthetic T4
fixture. The existing SV validation entry point compiles the real
`verification_top.sv` and `Memory` with `ACK_DELAY_CYCLES=2`; only the
test selects the added masked store and response tracing. The core port
holds `cyc` and `stb` from cycle 12 through cycle 40, completing five
requests at cycles 16, 22, 28, 34 and 40. At address `0x20`, a full write
seeds `0xA1B2C3D4` and an overwrite with mask `0xA` and value
`0x11223344` yields the read response `0x11B233D4`. The exact accepted
plan also checks the final signature and tohost writes. The test-side
response monitor verifies stable stalled fields. The validator's result
remains signature smoke.

Verilator 5.054 validation: `python -m unittest discover -s tests -p
test_regression_fixtures.py -k delayed_harness -q` passed in 5.435 s.
The same command with `-k named_directed_workload` passed in 10.854 s,
including its existing zero-delay positive and extra-write runs. In a
disposable copy of the internal SV responder, bypassing the delayed byte
mask made readback return `0x11223344`. The regression failed at accepted
event index 2 on `rdata`. The diff check passed. Production sources, the
ibex fixture and its saved comparison are identical to the prior checkpoint,
so the reviewed ibex final-job evidence still applies. The remaining M1
variable-latency and range/alignment gates and CFG-02 remain open.

## WRAP-01 / M1 strict SV Memory address subcheck — 2026-12-10

Accepted `f85d23c` adds opt-in `STRICT_ADDRESS_CHECKS` to the existing SV
Memory module for the classic profile. It checks four-byte alignment and
the exclusive end of the full `DATA_WIDTH / 8` byte span in 33 bits before
the backing array can truncate the address. The request is ineligible for
ACK and write on either timing path if those checks fail. A sampled
invalid request emits a misalignment or range diagnostic and terminates
simulation with a nonzero runtime exit.

The real Verilator 5.054 fixture uses a 64-bit bus, 68-byte memory and
two-cycle delay. A write and read at `0x3c` cover the last valid beat.
`0x40` crosses the range even with only its low four lanes enabled.
`0xfffffffc` crosses the 32-bit address boundary, and `0x12` fails
alignment. Each negative reaches the expected fatal diagnostic before a
write ACK and exits before the watchdog.

- `python -m unittest discover -s tests -p test_memory_response_delay.py -q`
  passed five tests in 13.524 s, including zero-delay and delayed regressions.
- `python -m unittest discover -s tests -p test_regression_fixtures.py -k
  delayed_harness -q` passed the real SV validator masked-write/readback
  case in 5.388 s.
- The real pinned default ibex rerun matched the saved config, source
  revision, wrapper digest, ordered inputs, normalized preprocess/final
  argv and cwd, return codes, and signature-smoke result. The probe used
  the committed Discover evidence blob
  `df4c5d844a233686e04ae3b6f248be16faa32412` in a disposable root.

Strict addressing is exercised at the SV Memory boundary. The normal
harness uses the parameter default. Seeded per-port wait scheduling,
real-core behavioral qualification, VHDL evidence, M1 and CFG-02 remain
open.

## WRAP-01 / M1 seeded SV per-port waits accepted — 2026-12-10

Accepted `cb68fa0` adds an optional seed to each SV Memory instance and
threads independent seeds through the two existing harness ports. The
responder latches a wait of 1 through the configured positive bound at
first sample and advances its sequence only on the accepting ACK edge.
Withdrawal and idle edges preserve the next draw. The no-seed responder
continues to use the existing fixed or combinational timing.

At bound 5 the exact synthetic split-port plan observes the data write
and read at trace cycles 14 and 26 with seed 5, and the core write and read
at trace cycles 20 and 24 with seed 2. Both ports first present a request
at trace cycle 12. The monitor checks the per-port holds, ACK edges and
readback values. A direct seed-2 responder test withdraws one request
before its ACK and waits idle before presenting another. Two runs of the
same executable observe exactly a write ACK at rising edge 13 and a
read ACK at edge 18 with data `0x12345678`.

- `python -m unittest discover -s tests -p test_accepted_bus_trace.py -q`
  passed eight real Verilator cases in 45.973 s, including the fixed-delay
  split-port and classic trace regressions.
- `python -m unittest discover -s tests -p test_memory_response_delay.py -q`
  passed six real Verilator cases in 18.231 s, including combinational,
  fixed, strict address, and seeded cancellation/repeatability checks.
- A disposable testbench with seed 2 and delay bound 0 exited at startup
  with the expected seed/bound diagnostic.
- The pinned default ibex rerun matched ordered inputs, wrapper digest,
  normalized preprocess/final commands and directories, return codes
  and signature-smoke result, using the same committed Discover evidence.

This closes the seeded wait-state acceptance for the synthetic classic
SV profile. Broader M1 workload/strictness checks, real-core behavior,
VHDL parity and CFG-02 migration remain open.

## WRAP-02-T2 typed response prerequisite — 2026-11-27

Accepted production commit `d0b9d48` lets an explicit VHDL `connections` value supply named members of an input record, rendered as a VHDL aggregate, and lets `main.py` forward an explicit `wrapper_generic_map` to the final validation harness. Empty/invalid record member expressions fail before rendering; GHDL checks the aggregate against the actual package record type. No authored neorv32 config or frozen effective-input baseline changed.

The pinned package defines `bus_rsp_t` as `ack`, `err`, `data`, with `rsp_terminate_c.ack='0'`; the frontend waits in `S_PENDING` for ACK. The disposable candidate connects both request records to the existing separate Memory instances, drives both response records from the wrapper's `core_*_mux` and `data_mem_*_mux` signals with `err='0'`, and explicitly sets `PIPELINED_WISHBONE=true` so the asynchronous memory ACK/data are sampled for the CPU's pending cycle. Its 47 CPU generic values still come only from the test overlay. The image independently has `00500593` at word 0 (`addi x11,x0,5`) and `02b02e23` at word 4 (`sw x11,0x3c(x0)`). Real GHDL 6.0.0 returned zero for both source imports, elaboration and runtime; the harness reported the `0x3c ← 5` marker and the VCD showed a `core_ack_mux` high pulse. The prior held-low termination response still times out in the same focused fixture.

High-risk focused validation: `test_pinned_neorv32_library_gate.py` passed 1 test in 0.482 s after the waveform assertion, `test_make_wrapper.py` passed 6 tests, `test_main_vhdl_call_capture.py` passed 3 tests, and `git diff --check` passed. No broad suite ran. The positive result is signature smoke evidence only: the existing Memory model acknowledges combinationally, ignores byte enables and lacks an accepted/completed transaction oracle. Reviewed production CPU selections, typed per-request response semantics, final protocol qualification, other pinned libraries and the frozen `--work=work` CFG-02 drift remain open. The Inspector boundary is unchanged.

## WRAP-02-T2 pinned final harness execution boundary — 2026-11-27

Accepted test commit `0668f60` advances the existing pinned neorv32 fixture through the actual final `main.py` → `simulate_to_check` → GHDL runtime path. The disposable config alone supplies 47 overlay-derived generic expressions and maps both response records to `rsp_terminate_c`; these are test inputs, not reviewed production selections or a memory adapter. With the pinned 20 sources and GHDL 6.0.0, source import, wrapper/harness import and elaboration return 0, then real `ghdl -r verification_tb` returns 1 after the testbench's `Timeout waiting for expected output` assertion. Wrapper classifies that failure as `runtime_error`; no signature success or accepted-event evidence is inferred. Each subprocess has a five-second test deadline, and the authored config hash remains unchanged.

High-risk focused runtime validation used `python -m unittest discover -s tests -p 'test_pinned_neorv32_library_gate.py' -q`: 1 test passed in 0.307 s; `git diff --check` passed. This test now proves final harness execution and honest failure classification under its disposable inputs. Reviewed CPU generic selections, typed response mapping and timing, a positive final-harness case with an independent transaction oracle, other pinned libraries, frozen `--work=work` CFG-02 drift and behavioral protocol qualification remain open. Production VHDL validation remains signature smoke-only.

## WRAP-02-T2 explicit cross-library entity binding — 2026-11-27

Accepted production commit `6ebbac9` passes the authored VHDL `work_library` into `generate_instance_vhdl`. An explicit non-`work` library now renders `u_processor : entity <library>.<entity>` and its library clause, with no unused component declaration; omitted/`work` libraries retain the prior component path. Library names outside the supported identifier form fail before rendering. This resolves the generated component's unbound-library failure through direct binding, consistent with [GHDL's direct entity form](https://ghdl.github.io/ghdl/pyGHDL/pyGHDL.dom.Concurrent.html) and [its documented unbound-component warning](https://ghdl.github.io/ghdl/using/InvokingGHDL.html).

Focused high-risk mapping validation passed `test_make_wrapper.py` (5 tests), `test_main_vhdl_call_capture.py` (3 mocked command/renderer tests), `test_vhdl_executable_mapping.py` (1 real GHDL positive/negative named-library core execution test), and `test_pinned_neorv32_library_gate.py` (1 real 20-source GHDL import/elaboration test); `git diff --check` passed. Pinned neorv32 elaboration returns 0 without a binding warning using only disposable overlay-derived generic values and `rsp_terminate_c` record expressions. Its runtime is intercepted, so this proves library-qualified binding at elaboration, not CPU execution or bus behavior. The synthetic core executes and detects a deliberately wrong later generic across separate `fixture_lib` and `work` libraries, providing a direct binding check.

Reviewed neorv32 generic selections, typed response mapping and timing, final pinned harness execution, other pinned libraries, frozen `--work=work` CFG-02 command drift and behavioral protocol qualification remain open. Production VHDL validation remains signature smoke-only.

## WRAP-02-T2 unmapped VHDL record input gate — 2026-11-27

Accepted production commit `b2ba956` prevents `generate_instance_vhdl` from emitting the scalar literal `'0'` for an unmapped input whose type is outside the existing bit/bit-vector fallback. The pinned neorv32 base config still lacks reviewed generic selections and deterministic connections; a disposable candidate with the 47 explicit test-only overlay values now fails before rendering with `Unsupported unmapped VHDL input ibus_rsp_i : bus_rsp_t`. Existing direct processor-port expressions remain available for an explicit mapping, and authored config/input bytes remain unchanged. This is a typed failure boundary, not a proposed neorv32 bus adapter or CFG-01 schema migration.

For the focused compiler checkpoint, the test-only candidate maps `ibus_rsp_i` and `dbus_rsp_i` to the package constant `rsp_terminate_c`. Real GHDL 6.0.0 completes source import, wrapper/harness import and elaboration; it warns that the generated `neorv32_cpu` component is unbound across the `neorv32` and `work` libraries. Runtime is intercepted, so this does not demonstrate that the CPU executes or that termination responses are correct. High-risk mapping validation used `test_make_wrapper.py` (4 tests), `test_pinned_neorv32_library_gate.py` (1 pinned compiler test), and `test_main_vhdl_call_capture.py` (3 call/argv tests); all passed, as did `git diff --check`. No broad suite ran.

Reviewed CPU selected values, typed bus connection semantics and response timing, explicit cross-library component binding, final harness execution, the frozen `--work=work` CFG-02 drift, other pinned libraries and behavioral protocol qualification remain open. Production VHDL validation remains signature smoke-only.

## WRAP-02-T2 required generic selection gate — 2026-11-26

Accepted production commit `e70ee04` makes `generate_instance_vhdl` reject required generic declarations without explicit, non-null `generic_map` values before wrapper rendering or GHDL. The pinned `neorv32_cpu` declares 47 required generics without source defaults, while its base operational config has `parameters={}` and omits `generic_map`. CFG-01 keeps selected design values distinct from catalog declarations/defaults; the overlay wrapper's defaults are evidence of an existing preset, not selections in this authored core config. This increment does not infer values from the catalog, overlay, `parameters`, or a new schema.

The focused pinned test confirms the base config now names missing `HART_ID` and late `NUM_HW_TRIGGERS` without writing a wrapper or invoking simulation. A disposable config with 47 explicit test-only values parsed from the pinned overlay proceeds through real `main.py` generation and GHDL source/harness imports to the next elaboration error: `ibus_rsp_i` receives an invalid scalar because connection inference was deliberately mocked to `{}`. No missing generic actual remains in that compiler result, but component binding and bus mapping are not proven. High-risk config/mapping validation used `test_make_wrapper.py` (3 tests), `test_main_vhdl_call_capture.py` (3 tests), `test_pinned_neorv32_library_gate.py` (1 real GHDL test) and `test_vhdl_executable_mapping.py` (1 synthetic GHDL test); all passed, as did `git diff --check`. No broad suite ran.

The frozen historical `--work=work` baseline and its CFG-02 command drift remain open. Reviewed CPU selected values, deterministic connections, final harness execution, other pinned libraries, CFG-02 equivalence and behavioral protocol qualification remain open; production VHDL validation remains signature smoke-only.

## WRAP-02-T2 explicit source-library forwarding — 2026-11-26

Accepted production commit `8461dc6` forwards an explicit VHDL `work_library` from `main.py::_build_wrapper` through `simulate_to_check` to the existing `validate_wrapper_simulation` library split. Configs without that field retain the default call shape, and authored JSON is not rewritten. The pinned neorv32 main-path compiler check now imports its 20 sources with `--work=neorv32`, imports generated wrapper and harness files with `--work=work`, and reaches GHDL elaboration errors for missing mandatory CPU generic actuals, including late `NUM_HW_TRIGGERS`; the old `cannot find resource library "neorv32"` error is absent. Connection inference is mocked to `{}` because the pinned config has no deterministic connection map, so this does not establish wiring or runtime behavior.

Medium-risk assembled-feature validation used the focused `test_main_vhdl_call_capture.py` (3 tests), `test_pinned_neorv32_library_gate.py` (1 test with real GHDL 6.0.0), and `test_vhdl_executable_mapping.py` (1 synthetic direct-wrapper execution test); each passed, as did `git diff --check`. No broad suite or behavioral RTL run was used. The frozen validation-API capture still records effective `--work=work` for neorv32 and must be reconciled as command drift under CFG-02; its historical evidence was preserved. Mandatory generic values, deterministic connections, final harness success, other pinned library assignment, prepared-source/frontend flags, CFG-02 equivalence and protocol qualification remain open. Production VHDL validation remains signature smoke-only.

## WRAP-02-T2 pinned neorv32 compiler gates — 2026-11-26

Accepted test commit `5568994` checks the pinned neorv32 config SHA-256 and source Git revision, drives its 20 selected VHDL files through actual `main.py` extraction and wrapper rendering, then runs the real GHDL 6.0.0 compiler boundary through `validate_wrapper_simulation`. The config omits connections, so `connect_interfaces` is mocked to `{}` to avoid model inference; `main.simulate_to_check` is mocked so the test can inspect both library assignments with separate build directories. The current effective `--work=work` path fails at elaboration because pinned RTL names the absent `neorv32` library. Assigning the 20 sources to `--work=neorv32` lets source import and harness import complete, then elaboration fails because the generated CPU component has no actuals for mandatory generics including `HART_ID` and the later `NUM_HW_TRIGGERS`. The test captures the split source/harness compile commands and confirms authored config immutability.

This medium-risk pinned-source mapping prerequisite used one focused executable test: `python -m unittest discover -s tests -p 'test_pinned_neorv32_library_gate.py' -q` passed 1 test in 0.136 s; `git diff --check` passed. No full suite or behavioral RTL run was warranted. Effective `--work=work` mismatch, deterministic connection and generic assignments, final `main.py` harness parity, other pinned source library classification, CFG-02 equivalence and protocol qualification remain open; production VHDL validation remains signature smoke-only.

## WRAP-02-T2 executable synthetic generic mapping — 2026-11-26

The prior Gemma worker's unfinished executable experiment was not accepted. Review of the preserved change found that its core declared no generics and emitted its marker unconditionally; its broadened signature parser could accept unrelated hex text. After confirming the coordinator's patch/archive preservation, this worker removed those unaccepted worktree edits and resumed from clean `fc7db2d`.

Accepted commit `7715657` adds one focused generated-wrapper execution test. Real `main.py` extraction and rendering put `WIDTH => 16` and a later `ENABLE => true` after a nested vector generic declaration into the core component. GHDL 6.0.0 imports, elaborates and runs the generated wrapper in `work`; the core assertion and note prove the values reached the executing instance. A copy with `ENABLE => false` fails at runtime, checking that the fixture detects a broken binding. `python -m unittest discover -s tests -p 'test_vhdl_executable_mapping.py' -q` passed 1 test in 0.120 s, and `git diff --check` passed. This medium-risk validation ran only the focused GHDL fixture, without a broad suite.

The authored fixture declares `work_library=fixture_lib`, but the current `main.py` call does not forward it; the direct GHDL probe deliberately compiles in effective `work`. It does not execute the final validation harness, classify pinned neorv32/F03x/T02x library tags, establish prepared-source/frontend flag parity, or prove CFG-02 equivalence. Effective `--work=work` mismatch, pinned-core mapping, and behavioral qualification remain open; VHDL production validation remains signature smoke-only.

## 2026-11-26 model switch and generic VHDL fixture acceptance

The project manager replaced the looping Wrapper Nemotron worker choice with Gemma 4 `ic-gemma/gemma-4-26b-a4b`. The main coordinator verified the 65,536-token model through OpenCode and the authenticated local vLLM provider, configured `chat_template_kwargs.enable_thinking=true`, and observed reasoning plus answer content in both paths. Nemotron dispatch `ctx_ced4a4dff77a` was stopped (`state=stopped`, terminal closed); its unfinished 24-line edit to `tests/test_main_vhdl_call_capture.py` was preserved at `/home/gabcro/Code/Processor_CI/coordination/delegation-reset-preservation/wrapper-gemma-switch-vhdl-fixture.patch` (SHA-256 `00e541d25b5084bb3e81c229807a77bd0f4779748f007910bf118575ed29315a`). The supervisor reviewed the diff and transcript, corrected its invalid VHDL generic declaration, and completed the narrowly scoped test directly after repeated worker context loops. No Gemma worker was needed for this increment.

Commit `fd4f640` accepts a medium-risk, test-only `WRAP-02-T2` prerequisite: a temporary generic-bearing `generic_cpu` source and config pass through real `main.py` VHDL extraction, `generate_instance_vhdl`, `generate_wrapper`, `simulate_to_check` and `validate_wrapper_simulation`. The generated core instance maps `WIDTH => 16` and `ENABLE => true`, while the harness does not inherit those core generics. The test pins all three intercepted GHDL argv lists, source/harness order, `-frelaxed-rules`, effective `--work=work` despite declared `fixture_lib`, and authored config byte immutability. `python -m unittest discover -s tests -p 'test_main_vhdl_call_capture.py' -q` exited 0, 3 tests in 0.057 s; `git diff --check` exited 0. No compiler or real HDL simulation ran under testing policy v3. This synthetic call-shape evidence does not prove source library tags, executable GHDL behavior, pinned-core generic parity, CFG-02 equivalence, or protocol qualification; production VHDL validation remains signature smoke-only. The project checklist records this prerequisite without checking `WRAP-02-T2` or a phase gate.

Project-manager tracker: [project-progress-checklist.md](project-progress-checklist.md). After each accepted Wrapper increment, update its matching checked sub-item, evidence commit and remaining gate; do not check a phase/M1–M4 from partial work or a worker self-report. Keep mocked argv, trace-only evidence and behavioral qualification distinct under testing policy v3.

## WRAP-02-T2-G2 balanced VHDL generic parser

Supervisor inspected the pinned neorv32 source and found the `generate_instance_vhdl` generic regex stopped at `VENDOR_ID : std_ulogic_vector(31 downto 0);`, truncating that type and omitting later generics. The one-file Gemma 4 `ic-gemma/gemma-4-26b-a4b` implementation ticket (dispatch `ctx_099befff1e13`) reused `_extract_balanced_parentheses` after stripping VHDL line comments and retained the existing generic splitting/rendering path. The exact ORCA receipt confirmed that model; its configured `enable_thinking=true` 65,536-context provider answered an authenticated probe before dispatch. Supervisor reviewed the diff, added one focused nested-type/later-override regression, and accepted commit `d3dae95`.

Medium-risk validation at the tested worktree: worker `python -m py_compile core/make_wrapper.py` and `python -m unittest discover -s tests -p 'test_main_vhdl_call_capture.py' -q` exited 0 (3 tests, 0.038 s); supervisor `python -m unittest discover -s tests -p 'test_make_wrapper.py' -q` exited 0 (2 tests, 0.001 s), and `git diff --check` exited 0. A separate read-only probe of the pinned neorv32 header confirmed its generated component retains `VENDOR_ID`, `RISCV_ISA_C` and `NUM_HW_TRIGGERS`. No real GHDL or full Wrapper suite ran. Source library tags, executable generated-wrapper mapping, pinned-core generic binding, CFG-02 command equivalence and protocol behavior remain open; production VHDL validation remains signature smoke-only.

## WRAP-02-T2-L1 VHDL source context propagation

Supervisor traced pinned neorv32 through `process_vhdl`, `generate_instance_vhdl` and `generate_wrapper`: its header contained `library neorv32;` and `use neorv32.neorv32_package.all;`, but the generated wrapper previously carried only the `use`. Gemma 4 `ic-gemma/gemma-4-26b-a4b` dispatch `ctx_99eccaddc04f` made a one-file change to collect whole `library` and `use` clauses in source order in the existing fifth return slot. The ORCA receipt confirmed the requested model; its configured `enable_thinking=true` provider returned an authenticated response before dispatch. Supervisor reviewed the diff and added one rendered-wrapper regression. Accepted implementation commit: `ac433a6`.

Medium-risk validation at the tested worktree: worker `python -m py_compile core/make_wrapper.py` and `python -m unittest discover -s tests -p 'test_make_wrapper.py' -q` exited 0 (2 tests, 0.001 s); supervisor reran the focused file after adding the regression, exit 0 (3 tests, 0.005 s), and `git diff --check` exited 0. A read-only pinned neorv32 render confirmed `library neorv32;` precedes its package `use` and wrapper entity. No GHDL command ran. The active main validation path still emits `--work=work` despite neorv32's declared library, so source library assignment, executable mapping, pinned generic binding, CFG-02 equivalence and behavioral parity remain open. Production VHDL validation remains signature smoke-only.

## Delegation reset and first acceptance gate — 2026-11-26

Supervisor runs as `gpt-6-sol` High in ORCA. `/home/gabcro/Code/Processor_CI/coordination/delegation-policy-v2.md` governs future implementation tickets. Former Medium Dispatch `ctx_f4fb3e7ff49d` and its Nemotron Dispatches `ctx_8d850dcb0c0c` (oracle) and `ctx_8070d1a9b27e` (baseline regeneration) were fenced; checksummed preservation is in root coordination. Baseline regeneration had no diff at freeze. OpenCode's effective `ic-nemotron/nemotron-3.5-super-vl` model body sets `chat_template_kwargs.enable_thinking=true`, `medium_effort=false`, with context 65536; the main coordinator independently confirmed authenticated direct vLLM and OpenCode reasoning responses. No new implementation worker was launched during this reset review. The pure oracle and real trace test increment was accepted as commit `6d571b1` after supervisor corrections and independent regressions; it remains trace evidence only.

Updated 2026-11-26. Scope: this Wrapper worktree only. Source of cross-tool configuration contract: RV-Bench `docs/audits/configuration-consolidation/`; the main coordinator owns CFG-01 decisions.

## Baseline and findings

- Worktree started clean. Current `main.py` writes `config_data['files']` to the authored JSON before final validation, and combines discovered/configured paths through `set`, losing input order.
- `core/hdl_process.py::_parse_signature` accepts one `(0x3c, 0x5)` store. This establishes smoke behavior only. The existing HDL unit test covers a missing memory file, not transaction acceptance or completion.
- `core/order_files.py` uses heuristic dependency sorting, including a package-first sort when no repository root is supplied. Preserve original order unless a proved dependency needs a move.
- Initial `python -m unittest discover -s tests -q`: 7 tests ran, 3 import errors (`colorlog`, `jinja2` missing). No HDL simulator success is claimed.
- OpenCode CLI listed `ic-nemotron/nemotron-3.5-super-vl` before launch. All implementation Dispatch receipts confirmed that model, on the local current worktree.

## Assignments and review gates

| Dispatch | Scope | Allowed files | Review state |
|---|---|---|---|
| `ctx_b5956a54a782` | Input immutability and ordered file merge | `main.py`, `tests/test_input_immutability_order.py` | Running; independently inspect diff, rerun tests, record commit |
| `ctx_3ffc8eb251e9` | Behavioral transaction checks | `core/hdl_process.py`, `internal/soc_main.cpp`, `tests/test_transaction_validation.py` | Running; independently inspect monitor semantics and negative fixture, rerun tests/simulation, record commit |
| `ctx_a49a1f5da68a` | Pinned known-good/known-failing fixtures | `tests/fixtures/**`, `tests/test_regression_fixtures.py`, fixture documentation | Running; independently inspect provenance and expected failure, rerun tests, record commit |

Do not mark an assignment accepted until its diff and tests have been reviewed. Commits and verified test results: pending.

## Pending decisions and next eligible tasks

- Main coordinator: CFG-01 effective-job and report contract shape. No new core schema/resolver here before that decision.
- Define supported Wishbone timing variant and the exact split-interface versus storage terminology with the main coordinator.
- After current changes are reviewed: typed mapping and explicit null handling (WRAP-01), VHDL parity and source/library binding (WRAP-02), generated integration report and Inspector/NTV handoff (WRAP-03).
- Preserve one authored operational core JSON; `source_sets.files` ordered RTL is distinct from `source_sets.source_files`; stage excludes preserve order and includes append; VHDL libraries are VHDL-only; selected design values live in `design.selected_values` and declarations in shared catalogs. Keep generated evidence separate and compare legacy behavior before replacing it.

## Approved shared handoff, CFG-CONTRACT v0

Coordinator message `msg_8ebb9c3808ab` approves pure legacy input handling, order preservation, fixtures, transaction validation and generated integration evidence. Source: `/home/gabcro/Code/Processor_CI/coordination/shared-contract-v0.md`. An immutable input record must retain flat legacy omissions, explicit nulls, empty maps/lists, spelling and effective behavior. The target source rules are recorded for planning only; no local `core-config/v1` parser, parameter-family resolver or stage override resolver is authorized before CFG-01 and legacy effective-input comparison. `march=rv32i` and `two_memory=false` are compatibility assumptions, not validated facts. A future replay record must include input/source digests, ordered sources, top, bindings, stage, frontend/version, exact argv, status and evidence references; signature and behavioral validation are separate gates. Worker constraints were relayed on 2026-11-26.

## Cross-tool configuration fixture pins

Coordinator message `msg_4e7dafc54af2` points to `/home/gabcro/Code/Processor_CI/coordination/cross-tool-fixtures.md` at RV-Bench commit `bc479527debe00bee704f16a86b2ae739114adad`. `ibex`, `neorv32`, `vexriscv_minimal`, `F03x` and `T02x` are exact config-semantic comparison cases, not behavioral pass/fail assertions. In particular, preserve ibex's `files`/`sim_files` distinction, vexriscv's authored `source_files`, and null/dual-interface ambiguities in the VHDL cases. The Wrapper fixture worker was told to pin separate transaction fixtures; no behavioral status is inferred from these cross-tool pins.

- Fixture worker `ctx_a49a1f5da68a` reported transient OpenCode model API `ECONNRESET` at retry 2; Dispatch remained running. No fixture result or test claim was accepted from this status.

## Review: ordered inputs and immutability commit

Coordinator authorized guarded stop of the source-order worker. `orca orchestration worker-stop --dispatch ctx_b5956a54a782` returned `state=stopped`, `processAction=closed_agent_terminal`, `alreadySettled=false` (request `9d11e1c6-159d-458a-b23e-678a349e6bc3`). Commit `01cfc5e` contains only `main.py` and `tests/test_input_immutability_order.py`; independently reviewed its diff and reran five focused unit tests: all passed. Removing the authored JSON write is accepted. Order preservation is partial: its merge places discovered sources before configured sources, and heuristic `_order_*` may still move files. A follow-on scoped OpenCode correction was dispatched as `ctx_9c1544f8b8fe` with the same verified model to put the selected legacy authored list first, then append discovered dependencies; no final acceptance of source order yet. Do not infer HDL validation from these mocked Python tests.

- Coordinator clarified source-order acceptance (`msg_6cfe075683d4`): selected legacy authored RTL list anchors order; discovered extras append; reorder only on evidenced dependency edge. Preserve `files`/`sim_files` precedence and `simulation_use_preprocessed`; never merge `source_files`. Independently verify exact simulated argv for configured-order and discovered-extra fixtures. Record CFG-02 mismatch without silently changing selection. Relayed to correction worker `ctx_9c1544f8b8fe`; acceptance remains pending.
- Transaction worker `ctx_3ffc8eb251e9` reported transient OpenCode model API `ECONNRESET` at retry 2; Dispatch remains running. No behavioral validation result is accepted from this status.

## Review: authored-first correction

Commit `3ff6499` independently reviewed: `main.py` now merges selected legacy authored RTL files before newly discovered paths, stable dedupe. Six focused unit tests rerun locally and passed; tests assert the exact `simulation_files` argument passed to `simulate_to_check` for authored-order and discovered-extra cases. This accepts the merge behavior but is not final source-order acceptance: tests mock `_order_sv_files`, and existing orderers can reorder unrelated files by heuristic priority. A distinct OpenCode worker `ctx_61626c4100b9` now owns `core/order_files.py` and `tests/test_order_files.py` for edge-only stable ordering and actual orderer tests. Verify compiler argv after that change; `simulation_use_preprocessed` and legacy `files`/`sim_files` selection remain unchanged. No HDL validation level follows from the six Python tests.

CFG-02 mismatch (recorded, not silently changed): CFG-02 is not defined in this Wrapper repo; only the pending CFG-01 effective-job decision exists (roadmap, `WRAP-01`/`WRAP-02`). The source-order correction preserves the existing legacy `files`/`sim_files` selection and order, never merges `source_files` into the RTL closure, and appends only genuinely additional discovered files in first-seen order. No selection behavior was altered to accommodate an undefined CFG-02; the cross-tool definition remains with the coordinator.

## Review: transaction commit rejected pending correction

Worker commit `0079423` (`core/hdl_process.py`, `internal/soc_main.cpp`, `tests/test_transaction_validation.py`) independently reviewed; eight focused tests reran and passed. The implementation does not yet satisfy WRAP-01 behavioral acceptance: `COMPLETE` is printed unconditionally after a fixed loop, bus lines are sampled whenever `cyc && stb` (including non-acceptance clock phases), and `fully_valid` tests only timestamp order and presence of that marker, not expected address/data/mask or response counts. It can call a signature-passing but transaction-wrong run a full pass; VHDL remains signature-only. The commit is therefore **not accepted as a behavioral gate**. Sent precise corrective requirements to Dispatch `ctx_3ffc8eb251e9` for a separate scoped commit and ORCA worker_done. Preserve its hash as unaccepted intermediate history; no `protocol_pass` or `directed_pass` claim.
- Coordinator accepted rejection rationale (`msg_729d6682ec21`) and set the corrective gate: completion must be an explicit testcase event after comparing expected accepted ordered address/data/mask and response cardinality, including delayed ACK and negative cases. BUS evidence requires clock-edge acceptance and ACK/response. VHDL stays `signature_only` or behavioral `unsupported` until equivalent checks exist. Relayed to transaction worker. Rejected commit `0079423` remains in history as review evidence.
- Orca generated an unrelated follow-up Dispatch `ctx_1387b52ae216` for the already completed source-order worker. It ended without a report and had no implementation scope; guarded stop returned `state=stopped`, `processAction=closed_agent_terminal` (request `059b03cc-7d9b-4ae4-910b-7fa0e6272540`). Original correction Dispatch `ctx_9c1544f8b8fe` remains `succeeded`; commit `3ff6499` retained. This stop makes no acceptance claim.

## Review: orderer commit and shared-branch race

Worker commit `31e995d` independently reviewed; 13 focused `tests/test_order_files.py` tests reran and passed. It removes packages-first priority and uses stable topological ordering on detected package/module/entity edges. Tests inspect ordered sources passed into `simulate_to_check` for SV and VHDL, but not yet the final compiler argv. A significant integration hazard was found: workers committed concurrently in the same worktree/branch. HEAD is `31e995d` (parent `4267388`), while `3ff6499` (authored-first correction) and `0079423` (rejected transaction implementation) are on an orphaned side chain. Their content remains as working-tree changes; do not reset or cherry-pick during active worker writes. Reconcile commits after workers settle and rerun tests against the integrated tree. Source-order acceptance remains pending this reconciliation and final argv check.
- Coordinator preserved side-chain refs: `coordination/wrapper-authored-first` -> `3ff6499f43281d2e5207f9372fa2ddf51c3750c0`; `coordination/wrapper-transaction-rejected` -> `0079423a1e350ce423c5ffc3c562d67e06769c61`. Active fixture and transaction workers were instructed to make no further commits or branch-pointer changes; supervisor will reconcile and commit serially after review. Do not promote rejected `0079423` as behavioral validation.

## Review: corrective transaction commit still unaccepted

Commit `cb1ff8b` was made while no-commit guidance was in flight; HEAD now includes it and fixture follow-up `94c2c04`. Independently reran full `python -m unittest discover -s tests -q`: 44 tests passed in 17.956 s. Diff review found `trace_consistent` still aliased as `fully_valid`, and a signature plus trace-consistent branch returns `smoke_only=False` with `Full transaction validation passed`, despite no expected address/data/mask or response-cardinality comparison; `COMPLETE` still indicates only fixed-loop end. Thus this commit is **not accepted as a behavioral gate**. Worker has been told to make no further commit, remove full-validation claims, keep all signature success smoke-only, and report exact task/dispatch IDs. ORCA rejected two completion attempts for missing IDs. Full-suite pass does not override this semantic failure.
- Coordinator preserved unaccepted transaction and fixture refs at `coordination/wrapper-transaction-unaccepted-v2` and `coordination/wrapper-fixtures-v2` (`msg_4804bcd2bfd6`). Agreed gate: trace consistency is evidence only, never `smoke_only=False`, `fully_valid=True`, or a full-validation reason; loop-end marker is not testcase completion. No-commit corrective instruction and exact worker_done IDs relayed to worker. Supervisor will serialize any accepted fix after independent review.
- Transaction worker interpreted the behavioral acceptance gate as requiring immediate full protocol and VHDL implementation. Clarified (`msg_2078f62917e9`) that its current corrective scope is the narrow labeling fix in its three original files: no full-validation claim, signature success smoke-only, no true `fully_valid` alias, loop end clearly identified, and negative wrong-trace test. Full edge/ACK oracle, delayed response and VHDL parity remain distinct future tasks. No further worker commit authorized.

## Transaction correction Dispatch recovery

Original transaction Dispatch `ctx_3ffc8eb251e9` repeatedly sent `worker_done` without required task/dispatch IDs despite explicit instructions; Orca rejected them. Inspection found no uncommitted transaction-code diff after the latest purported correction, and ten focused transaction tests passed against still-unaccepted `cb1ff8b`. Guarded stop returned `state=stopped`, `processAction=closed_agent_terminal` (request `3e1c7321-090b-47a0-93f6-2294992c9337`). A fresh, narrow, **no-commit** OpenCode Dispatch `ctx_d453d84e8c8b` / task `task_cd13234275c0` was launched with verified `ic-nemotron/nemotron-3.5-super-vl` for honest smoke/trace labeling and a negative wrong-transaction test. No behavioral qualification accepted yet.

## Review: fixture commits need correction

Independently inspected fixture commits `4267388` and `94c2c04` and launched real `tests/test_regression_fixtures.py`. The synthetic provenance is explicit, but test assertions overclaim: `known_good` is only signature smoke and asserts `fully_valid`; `signature_pass_behavior_fail` emits wrong data at `0x3c`, so it actually fails `_parse_signature` and is not signature-pass/behavior-fail. The original fixture Dispatch `ctx_a49a1f5da68a` ended without worker_done and was guarded-stopped (`state=stopped`, terminal closed, request `226b3993-9e35-4bee-99af-e1420079cc69`). A fresh no-commit OpenCode fixture correction was dispatched as `ctx_395dd780f26b` / task `task_b121c69f202b` to make claims and fixture traffic honest. Existing fixture commits are **not accepted as behavioral regression evidence** until corrected and rerun.
- Coordinator fixture gate (`msg_5f0a0f39f100`): negative synthetic fixture must pass exact legacy `(0x3c, 0x5)` signature, then fail a separately specified expected bus transaction with first trace divergence. Positive fixture claims only observed signature/trace level. Require separate positive and negative commands with exact expected exit/status; preserve rejected fixture commits and review. Relayed to no-commit worker `ctx_395dd780f26b`.

## Accepted narrow trace-label correction

Replacement worker `ctx_d453d84e8c8b` supplied an uncommitted correction and valid ORCA worker_done. Independently reviewed the three-file diff and reran ten focused transaction tests (pass). It removes the `fully_valid` alias and the false full-validation success branch; every SystemVerilog signature success is now `smoke_only=True`, and the fixed-loop marker is `END_OF_SIM`, explicitly trace evidence rather than testcase completion. Supervisor serialized this reviewed correction as commit `146b7ca` (`core/hdl_process.py`, `internal/soc_main.cpp`, `tests/test_transaction_validation.py`). This **does not implement** accepted edge/ACK transaction validation, expected address/data/mask oracle, delayed ACK, or behavioral pass. VHDL signature success still had misleading default evidence fields; a distinct no-commit OpenCode worker `ctx_b1bdf88ad98d` / task `task_7ac526de3f2e` was launched for VHDL signature-only labeling.

## Accepted VHDL evidence label

Worker `ctx_b1bdf88ad98d` returned valid ORCA worker_done with uncommitted edit. Independently reviewed `core/hdl_process.py` and new `tests/test_vhdl_validation_label.py`; two focused mocked VHDL tests passed. Supervisor committed the reviewed change serially as `0a31315`. A VHDL expected-signature run now reports `stage=signature`, `smoke_only=True`, `signature_found=True`, with explicit signature-only reason. A missing signature remains `signature_missing`. This is evidence labeling only; no GHDL behavioral validation is claimed.

## Accepted fixture correction and source-order integration

Fixture correction worker `ctx_395dd780f26b` ended without worker_done; the finished idle Dispatch was guarded-stopped (`state=stopped`, terminal closed, request `e2c8f813-fdc2-44ee-a846-847676bc68cb`). Independently reviewed its fixture diff, corrected two overclaiming documentation lines, and ran real Verilator fixture tests: all four passed in 17.264 s. Separate positive command `python -m unittest discover -s tests -p 'test_regression_fixtures.py' -k test_known_good_passes -q` exited 0; expected result is signature-smoke `pass`, independent test-side oracle no divergence. Separate negative command with `-k test_signature_pass_but_behavior_fail` exited 0; expected result is signature-smoke `pass` and independent test-side oracle first divergence `extra` at index 1, address `0x3c`, data `0x9`, after exact legacy signature `(0x3c,0x5)`. Supervisor serialized fixture correction as `dca0243`. The oracle collapses consecutive identical text traces and does **not** prove clock-edge acceptance/ACK, so this is a synthetic regression demonstration rather than production behavioral qualification.

For source order, independently reran seven input/order tests and thirteen orderer tests, all passed. Verified final Verilator compile argv under mock capture for configured order `[m.sv,a.sv]` and discovered extra `[m.sv,a.sv,z.sv]`; both preserved source order and returned intentional `compile_error` from the capture stub. Supervisor serialized accepted authored-first merge as `f6e949d`. Existing legacy `files`/`sim_files` selection and `simulation_use_preprocessed` behavior remain. `source_files` is not merged. The compiler-argv check is a mocked command capture, not a successful HDL compile. Real source-order equivalence across CFG-02 pinned configs is still pending.

## Integrated verification and next gate

After serial commits `146b7ca`, `0a31315`, `dca0243` and `f6e949d`, full `python -m unittest discover -s tests -q` passed: **46 tests in 18.082 s**. This includes real Verilator synthetic fixture runs and mocked VHDL label tests; it does not include a real GHDL behavioral run or accepted-edge/ACK protocol oracle. The production Wrapper still cannot claim `protocol_pass` or `directed_pass`. Next eligible bounded implementation tasks: (1) clock-edge accepted-transaction monitor with ACK/response, masks and expected ordered sequence under delayed ACK; (2) VHDL equivalent harness/trace comparison; (3) typed connection plan and generated integration evidence after CFG-01 contract decision. Prior rejected commits `0079423` and `cb1ff8b` remain documented as unaccepted behavioral claims. Inspector remains untouched.

## Active next bounded worker

Launched supervised local OpenCode worker `ctx_f9823e2783f1` / task `task_2ff091874b47` with verified `ic-nemotron/nemotron-3.5-super-vl` for accepted clock-edge/ACK bus event instrumentation in `internal/verification_top.sv`, `internal/soc_main.cpp`, and `tests/test_accepted_bus_trace.py` only. Worker must not commit or claim behavioral qualification. Review diff and real Verilator test before any supervisor commit. Delayed ACK memory stimulus, expected address/data/mask oracle, response cardinality, VHDL parity and typed mapping remain separate pending tasks.

## Recovery review and edge-timing correction

The prior OpenCode Dispatch `ctx_f9823e2783f1` is stopped without a valid completion report. Its uncommitted diff adds ACK output and rising-phase BUS logging; two real Verilator synthetic tests passed locally (`python -m unittest discover -s tests -p 'test_accepted_bus_trace.py' -q`, 2 tests, 11.074 s). Independent review found that the C++ loop samples signals **after** rising-edge `eval()`, so a state transition can replace the just-accepted request with the next state's values. This is not accepted-edge evidence yet; no commit or validation-level change was accepted. A correction worker, `ctx_3491085bca8f` / task `task_61d15a1446a7`, launched locally with receipt-confirmed `ic-nemotron/nemotron-3.5-super-vl`, owns the pending instrumentation files and synthetic fixtures. It must fix sampling, include SEL and port identity, and test immediate, delayed, absent and consecutive responses with real Verilator; it must not commit. Supervisor review and test rerun remain required before serial commit.

Coordinator correction: `F03x` and `T02x` omit parameters; neither has explicit-null parameters. `T02x` has explicit-null connection bindings. CFG-02's 202-config native RV-Bench baseline is pinned at `coordination/cfg02-legacy-baseline-v1.json`; migration remains gated by CFG-01 and shadow comparison. No production schema/resolver was implemented here.

## CFG-01 decision received

Main approved `coordination/cfg01-api-decision.md` for neutral contract implementation and read-only shadow comparison. Wrapper may inspect the `load_legacy` / `resolve_job` shapes and compare exact ordered legacy effective inputs, including `prefer_sim_files`, `simulation_use_preprocessed`, null/omission/empty distinctions, flags and VHDL libraries. No production Wrapper `core-config/v1` parsing or resolver switch is authorized before CFG-02 consumer comparisons. This decision does not alter the independent accepted-edge and expected-transaction gates. Any contract mismatch is sent to main for resolution.

## Edge review: parser regression and correction

Correction Dispatch `ctx_3491085bca8f` ended without worker_done and was guarded-stopped (`processAction=closed_agent_terminal`, request `334cb07a-2594-4090-a991-93e6219fddbf`). Its uncommitted pre-edge sampling change passed four new real Verilator tests (23.165 s), including immediate/delayed/no-ACK/back-to-back stimuli. Independent integration rerun of `tests/test_regression_fixtures.py` failed 2/4: the new six-field `BUS` line broke the existing five-field consumer in `core/hdl_process.py` and fixture oracle, so known-good and negative divergence assertions changed. The change is **not accepted** and no trace or protocol validation claim follows. A new local, model-verified no-commit OpenCode worker `ctx_651b92599109` / task `task_96cdfb6614ff` must restore byte-compatible legacy `BUS` records and add a separate accepted-event record with port and mask, then rerun both real Verilator fixture suites. Supervisor will review and rerun before serial commit.

Main's next evidence gate, after edge review: freeze a read-only exact legacy Wrapper effective-input baseline for `ibex`, `neorv32`, `vexriscv_minimal`, `F03x`, `T02x` where executable: selected top, ordered normal/sim/wrapper RTL, authored source list, include dirs, VHDL library/generics, flags and exact simulator/compiler argv. Record unavailable source/tool conditions; current Wrapper behavior is the oracle. Then inspect `coordination/cfg01-api-decision.md` and the neutral package for concrete field/API/precedence mismatches with code locations. No production migration yet.

## Accepted edge trace and read-only CFG-02 Wrapper capture

The compatibility correction Dispatch `ctx_651b92599109` ended without worker_done and was guarded-stopped (`processAction=closed_agent_terminal`, request `66420697-0984-4c3f-b726-ecb827c24b9b`). Independently reviewed the final diff: pre-edge `cyc/stb/ack` values drive one accepted-event record at each rising edge, while the five-field legacy `BUS` record is restored and a separate `ACCEPTED_EVENT` carries port, SEL, address and data. Reran full `python -m unittest discover -s tests -q`: **50 tests passed in 42.792 s**, including four accepted-event and four legacy real Verilator fixture tests. Serialized this accepted trace-only change as `08a375a`. No expected bus oracle, response-cardinality gate, VHDL parity or `protocol_pass` is claimed.

Read-only CFG-02 input/argv capture is in `docs/legacy-wrapper-effective-input-baseline.json` with caveats and concrete mismatch list in its paired Markdown report. Four configs had present source RTL and yielded intercepted compiler/runtime argv; `vexriscv_minimal` lacked generated `VexRiscv.v` until its recipe runs. No captured compiler/simulator command was executed, and the main generation/discovery path remains uncaptured. Thus this is an exact validation-API command capture with selected legacy inputs, **not** a final full `main.py` effective-job equivalence proof. Neutral package remains unused in production.

## Active expected-event oracle worker

Launched local supervised OpenCode Dispatch `ctx_8d850dcb0c0c` / task `task_f94f904c03f2` with receipt-confirmed `ic-nemotron/nemotron-3.5-super-vl` for a pure `ACCEPTED_EVENT` parser and expected ordered transaction comparator in `core/transaction_oracle.py` and focused tests. It must require exact cardinality and report the first divergence; absence of a plan remains unknown, and END_OF_SIM cannot imply testcase completion. It must not edit the production signature validation path, commit, or claim protocol qualification. Independent diff review and focused/real fixture rerun are pending. Main coordinator received the edge/CFG-02 milestone in ORCA message `msg_f206806b9d32`.

Main independently accepted `08a375a` after four real Verilator fixture passes and accepted `8b679a8` as an API capture, with final `main.py` argv equivalence still open. It requested a checked-in read-only regeneration command/test and normalized source root plus build dir before CFG-02 argv acceptance. A separate local no-commit OpenCode Dispatch `ctx_8070d1a9b27e` / task `task_d42075706f7d` launched with receipt-confirmed `ic-nemotron/nemotron-3.5-super-vl`, scoped only to the capture script/test and paired baseline documents. It must avoid the active oracle worker's files. Supervisor review and rerun remain pending. Keep ibex source precedence, neorv32 work-library, VHDL generic, and Dual-memory distinctions explicit.

Main reports neutral package `89ac119` now has an explicit Wrapper files-first pre-discovery projection matching all five pinned copied capture cases (17 package tests). This is a **shadow match**, not a production parser/argv switch. The capture worker was told that omitted `include_dirs` must retain raw omission/null state separately from `main.py`'s effective `[]`; SOURCE_ROOT and BUILD_DIR both need stable normalization. Final `main.py` command and VHDL generic/library comparisons remain open.

## First reset-gate review and accepted commit — 2026-11-26

The preserved oracle worker `ctx_8d850dcb0c0c` left `core/transaction_oracle.py` and `tests/test_transaction_oracle.py` untracked, plus imports in `tests/test_accepted_bus_trace.py`. Independent review found that comparator length checks ran before shared-prefix field checks, hiding an earlier mismatch behind a later missing/extra event; malformed parsing discarded valid preceding events. The supervisor fixed both and added focused tests. It also pinned explicit expected events and exact cycles for the immediate ACK, delayed ACK, no ACK and back-to-back real Verilator fixtures. The separate baseline-regeneration Dispatch `ctx_8070d1a9b27e` left no diff, so no baseline regeneration work was accepted.

| Check | Independent result |
| --- | --- |
| `python -m unittest discover -s tests -p 'test_transaction_oracle.py' -q` | 26 passed |
| `python -m unittest discover -s tests -p 'test_accepted_bus_trace.py' -q` | 4 real Verilator fixtures passed, 23.846 s |
| `python -m unittest discover -s tests -p 'test_regression_fixtures.py' -q` | 4 real Verilator legacy fixtures passed, 18.102 s |
| Full `python -m unittest discover -s tests -q` | 76 passed, 44.530 s |
| Diff review and serial commit | `6d571b1 Add trace-only expected accepted-event oracle` |

`compare(None, stdout)` remains `unsupported`; an explicit empty plan expects zero events; malformed lines preserve prior parsed evidence. The oracle is pure and is not wired into `core/hdl_process.py`; signature success remains `smoke_only=True`. The real trace tests establish exact emitted records for synthetic fixtures. They do not establish a response-cardinality invariant, explicit testcase completion, a production behavioral gate, real-core correctness or VHDL parity. No `protocol_pass` or `directed_pass` claim follows.

## Reconciled roadmap and pending decisions

Coordinator direct follow-up while this supervisor reached a usage limit: inspected the real `signature_pass_behavior_fail` stdout (signature smoke pass; `ACCEPTED_EVENT` writes 0x5 at cycle 12 and 0x9 at cycle 14), then committed the negative read-only pure-oracle assertion as `7ac0f2c`. The oracle rejects the extra event at index 1; production validation still reports `smoke_only=True`. Independent `python -m pytest -q tests/test_regression_fixtures.py`: **4 passed**. The already dispatched local worker later preserved this assertion and added the positive check; completion review is recorded below.

Follow-up oracle correction: a later malformed `ACCEPTED_EVENT` previously masked an earlier valid-event mismatch or extra event. `compare` now checks the parsed prefix and any earlier extra before reporting the malformed line; two focused regressions pin that order. Independent `python -m pytest -q tests/test_transaction_oracle.py`: **28 passed**; diff check clean. Trace evidence only.

`processorci_wrapper_roadmap.md` now marks config immutability, stable selected-source ordering, synthetic fixtures and this trace-only oracle as completed increments while retaining original phases and WRAP-01/02/03 IDs. Section 14 has bounded next tickets and acceptance criteria. WRAP-01-T2 is accepted through `7ac0f2c` and `96a806e`; the next eligible bounded work is WRAP-02-T1a, a read-only reproducible validation-API capture. Before implementation delegation, supervisor must inspect exact capture code and outputs and provide code/test design under policy v2. WRAP-01-T3 needs the main coordinator's Wishbone timing and split-interface/storage decision. WRAP-01-T4 and WRAP-03 report promotion require a separately reviewed response monitor and report contract. CFG-01 permits neutral package shadow comparison, while production Wrapper remains on legacy inputs pending CFG-02 exact final `main.py` argv and VHDL library/generic comparison. Inspector remains untouched.

## Active bounded follow-on after first gate

For WRAP-01-T2, supervisor inspected `tests/test_regression_fixtures.py`, `core/hdl_process.py::_result`, and actual real Verilator fixture output. `known_good` emitted exactly one `ACCEPTED_EVENT:core` signature write at cycle 12; `signature_pass_behavior_fail` emitted that event plus an extra write of `0x9` at cycle 14. Both production results were `status=pass`, `smoke_only=True`, `signature_found=True`. The result API exposes `stdout_tail`, so the test-side oracle must use that once and assert exact event count to detect truncation. This supports only a bounded test-side trace divergence.

Before dispatch, local ORCA showed the current Codex supervisor session, OpenCode's Nemotron model body was checked (`enable_thinking=true`, `medium_effort=false`, context 65536), and an authenticated request to the actual vLLM endpoint returned nonempty `reasoning` and content without exposing credentials. Launched local OpenCode `ic-nemotron/nemotron-3.5-super-vl` Dispatch `ctx_152cbf55e1d9` / task `task_e03535aaf6e0`, worker ID `WRAP-01-T2-NEM-01`, in the current Wrapper worktree. Its only allowed file is `tests/test_regression_fixtures.py`; it must not commit and must preserve the legacy BUS assertions and production smoke-only status. The worker reported `worker_done` succeeded. Supervisor reviewed its single-file diff against coordinator commit `7ac0f2c`, reran `test_regression_fixtures.py` (4 real Verilator tests, 18.580 s), `test_transaction_oracle.py` (28 tests), and the full suite (78 tests, 42.835 s), all passing. The accepted worker addition was serialized as `96a806e`; it supplies the positive known-good accepted-event assertion and exact negative extra-event fields without changing production validation. ORCA later emitted a mail-routing warning for a message aimed at the already finished worker across Runs; it did not affect the code or test result. No other worker is active in this Wrapper run.

## Active WRAP-02-T1a read-only capture worker

Supervisor inspected `docs/legacy-wrapper-effective-input-baseline.json`, the five current RV-Bench config files/source revisions, `main.py` source selection/order/flag path and `core/hdl_process.py::validate_wrapper_simulation`. All five config SHA-256s and source Git HEADs match the pinned baseline; four have present selected RTL and overlay wrappers, while `vexriscv_minimal` lacks generated `VexRiscv.v`. A temporary supervisor spike intercepted `_run_capture` and reproduced the four available `commands_normalized` lists exactly (ibex 2 calls, neorv32/F03x/T02x 3 each), with no compiler or simulator execution. The comparison design preserves `files`-first Wrapper selection, ordered RTL, separate authored `source_files`, raw omission/null state, effective omitted `include_dirs=[]`, declared versus effective VHDL work-library distinction, exact flags and command order. It normalizes both source root and temporary build dir and keeps final `main.py` argv outside this ticket.

Audited ORCA Run workers before dispatch: the local WRAP-01-T2 worker was succeeded and released; the main Run had no active worker in this Wrapper worktree. Rechecked actual OpenCode Nemotron full-thinking request body and authenticated provider reasoning in this supervisor session. Launched local OpenCode `ic-nemotron/nemotron-3.5-super-vl` Dispatch `ctx_04f0cc1fc6c2` / task `task_76c53395a780`, worker ID `WRAP-02-T1A-NEM-01`, on the current Wrapper worktree. Allowed files are only new `scripts/check_legacy_wrapper_capture.py` and `tests/test_legacy_wrapper_capture.py`; no baseline or production edit and no worker commit. Pending diff review, independent command/test rerun and serial acceptance commit. The output can establish validation-API argv reproducibility only, not final generated-wrapper argv, HDL execution or CFG-02 production migration.

## WRAP-02-T1a first attempt stopped for context loop

At the user's 54-minute check, Dispatch `ctx_04f0cc1fc6c2` remained `ready/input_accepted`, live and apparently working but had created no allowed files or worktree diff. Its transcript showed repeated restarts of the same `main.py`, `core/hdl_process.py`, `core/order_files.py` and 1,181-line baseline inspection after context checkpoints, with no implementation or completion report. This is a context/scope failure of the implementation prompt, not a validated capture result. Supervisor fenced it with `worker-stop`; ORCA returned `state=stopped`, `processAction=closed_agent_terminal`, request `1955fcb3-231e-4af0-a29f-5aaa674ac9e9`. No work was accepted. The retry must be substantially narrower, with a near-code skeleton and no broad repository exploration or full baseline read.

## WRAP-02-T1a narrow retry

After fencing the context-loop attempt, supervisor supplied a 34-line local scaffold in `scripts/legacy_wrapper_capture.py` containing only the exact `capture_api_argv` signature and stub. The retry specification replaces that stub with the already spiked `_run_capture` interception algorithm and one exact four-case command assertion; it explicitly excludes full baseline parsing, VexRiscv, CLI, raw-field comparison and final `main.py` argv. Verified OpenCode Nemotron's full-thinking model body and audited the local ORCA Run: prior capture worker stopped/released and no active Wrapper worker. Launched local Dispatch `ctx_16ee9e83f557` / task `task_126f231832ac`, worker ID `WRAP-02-T1A-NEM-02`, with a 600-second ORCA deadline. Allowed files are the scaffold and one new focused test; no worker commit. Pending independent diff review and test rerun. If this narrow retry also fails, supervisor will implement the difficult part directly rather than cycle another broad prompt.

## WRAP-02-T1a command-capture increment accepted

Narrow retry Dispatch `ctx_16ee9e83f557` / task `task_126f231832ac` returned `worker_done` succeeded with only the scaffold implementation and one new focused test. Independent review found its test normalized the old raw `commands` using a broad temporary-path regex rather than comparing against pinned `commands_normalized`; supervisor corrected the test to use the committed normalized command arrays and resolved test-file path. Reran `python -m unittest discover -s tests -p 'test_legacy_wrapper_capture.py' -q`: 1 test passed in 0.021 s. Serialized the reviewed two-file increment as `6e4a25a`. It intercepts `core.hdl_process._run_capture` and matches ibex (2 calls) plus neorv32/F03x/T02x (3 each) without executing HDL. The test uses baseline-selected inputs and does not independently regenerate raw field states, source selection, VexRiscv unavailability, or final `main.py` argv; these remain for the next comparator increment. No behavioral or CFG-02 production migration claim follows.

## Active WRAP-02-T1a raw-field microticket

After accepting the four-case mocked API command increment `6e4a25a`, supervisor inspected the exact pinned field mappings and added only a `compare_input_fields` stub to `scripts/legacy_wrapper_capture.py`. The supplied implementation design compares each legacy raw-field presence state, `files`-first effective selection, independent authored `source_files`, top, include dirs, declared VHDL library/generics, ordered flags, interface/connection values and T02x null bindings without writing inputs. Rechecked OpenCode Nemotron's full-thinking model body and audited the local Run: previous retry succeeded; no active Wrapper worker. Dispatched local OpenCode `ic-nemotron/nemotron-3.5-super-vl` as `ctx_895d675935b1` / task `task_a609d5583a16`, worker ID `WRAP-02-T1A-RAW-01`, with a 600-second deadline. Allowed files are the scaffold and its focused test only; no worker commit. Pending independent diff/test review and serial acceptance. VexRiscv source unavailability, full five-case regeneration CLI and final `main.py` argv remain separate.

## Mandatory testing policy v3 applied

`/home/gabcro/Code/Processor_CI/coordination/testing-policy-v3.md` now supersedes earlier automatic per-worker reruns and test quotas. Classify each ticket before dispatch as low, medium or high risk; set a small worker validation budget; inspect credible worker evidence and rerun only for incomplete evidence, code changes, failures, integration changes or a feature checkpoint. Reserve full Wrapper suites and real RTL runs for justified integration/milestone or bus/memory/mapping behavior. Keep successful logs quiet and bounded. The active WRAP-02-T1a raw selection/field comparator is **medium risk** (legacy selection and metadata), with one existing targeted test command as its validation budget; no full suite or RTL run. ORCA correction `msg_8048b7ad4dfa` sent to the active worker. This increment is not a feature-complete five-case regeneration comparator; source unavailability and CLI comparison remain open. Track implementation and test time separately where available.

## WRAP-02-T1a raw-field retry stopped; supervisor increment accepted

At the user's second long-run check, Dispatch `ctx_895d675935b1` still had no worker diff beyond the supervisor's pre-existing stub. Its transcript repeatedly reverified the same five baseline mappings after stating they were understood, with no implementation or completion; this was another context/scope loop. Supervisor fenced it with `worker-stop` (`state=stopped`, `processAction=closed_agent_terminal`, request `ee6e6f4e-5440-47e0-a53e-4722eba85570`). Under delegation policy v2, supervisor implemented the small comparator directly rather than issue a third worker prompt. Commit `2dfb007` adds raw omission/explicit-null/present states, exact flat legacy selection and field comparisons, plus one focused regression covering all five pinned configs, omitted-versus-null source_files and T02x null connection mutation. This medium-risk increment passed `python -m unittest discover -s tests -p 'test_legacy_wrapper_capture.py' -q`: 2 tests in 0.062 s. No full suite or RTL run was needed under testing policy v3. It still uses pinned config paths and does not provide a five-case regeneration CLI or source-unavailability classification; final `main.py` argv remains open.

## WRAP-02-T1a five-case API regeneration accepted

Supervisor completed the remaining read-only comparator locally after two context-loop worker failures. `compare_capture` checks the five pinned config digests and source revisions, raw field projections, files-first selection and pre-discovery order, missing sources/wrapper artifacts, and four available API command sequences after source-root, RV-Bench-root and build-dir normalization. It reports `vexriscv_minimal` unavailable without running its generator. Focused `python -m unittest discover -s tests -p 'test_legacy_wrapper_capture.py' -q` passed 3 tests in 0.602 s, including a mutated pinned command rejection; the CLI command in the paired baseline document exited 0 with `5/5 Wrapper validation-API captures match`. This is a medium-risk capture/parsing feature checkpoint under testing policy v3, so no full Wrapper suite or real RTL run was needed. The production Wrapper still uses legacy inputs; final `main.py` argv, VHDL library/generic parity and CFG-02 migration remain open.

## WRAP-02-T1b first bounded final-call prerequisite

After T1a acceptance, supervisor inspected `main.py::_build_wrapper`, `core/hdl_process.py::simulate_to_check`, and existing input/order mocks. The medium-risk single-case check `tests/test_main_vhdl_call_capture.py` captures the actual final `main.py` call boundary for pinned `neorv32` while mocking HDL extraction, generation and simulation: selected 20 VHDL RTL files stay ordered, `second_memory=True` follows the declared Dual interface despite `two_memory=false`, `is_vhdl=True`, include flags and extra flags remain empty, and the declared `work_library=neorv32` is not forwarded to the legacy simulation call. The authored config bytes remain unchanged. `python -m unittest discover -s tests -p 'test_main_vhdl_call_capture.py' -q` passed 1 test in 0.017 s. This is argument-call evidence, not final GHDL argv or executable parity; a generic-bearing fixture and other pinned cases remain open. Testing policy v3 does not call for a full suite or real RTL run at this metadata checkpoint.

## WRAP-02-T1b bounded GHDL argv prerequisite

At handoff HEAD `52b199e`, the Wrapper worktree was clean. The supervisor inspected `_build_wrapper` through `simulate_to_check`, `validate_wrapper_simulation` and `_run_capture`. The all-Run ORCA audit found only this Codex supervisor active in the shared Wrapper worktree. OpenCode's effective `ic-nemotron/nemotron-3.5-super-vl` entry had `enable_thinking=true`, `medium_effort=false` and context 65536; a small authenticated request returned nonempty reasoning and content. No new implementation worker was dispatched: the prior two context-loop attempts had produced no diff, so the supervisor implemented this one-test prerequisite directly under delegation policy v2.

The medium-risk test drives the pinned `neorv32` config through the real `main.py` selection/order path, `simulate_to_check` and `validate_wrapper_simulation`, then intercepts `_run_capture`. HDL extraction and wrapper generation are mocked; a temporary wrapper artifact lets the validation path construct all three GHDL commands without running a compiler. Exact argv asserts the authored 20-file source order, generated-wrapper argument, harness files, `--work=work`, workdir/search path and command order. This makes the existing declared `work_library=neorv32` versus effective `work` gap explicit at the main validation path. The authored config bytes remain unchanged. Focused `python -m unittest discover -s tests -p 'test_main_vhdl_call_capture.py' -q` passed 2 tests in 0.032 s; no full suite or real RTL simulation was run for this read-only capture.

This is a mocked final-call argv prerequisite, not mapped-wrapper or executable parity. Production remains signature smoke-only. Next gates are real generated-wrapper mapping/preparation, a generic-bearing VHDL fixture distinguishing wrapper instance generics from harness generics, final argv with those settings, and real GHDL only when behavioral/mapping integration is ready. Preserve files-first selection, source order, authored config immutability, VHDL-only library semantics, unavailable generated VexRiscv RTL and the neutral CFG-02 boundary; no CFG-02 migration follows from this capture.

## WRAP-01-T3 response-edge design and bounded instrumentation ticket — 2026-11-27

At clean accepted HEAD `b5ede85`, supervisor reviewed `internal/verification_top.sv`, `internal/soc_main.cpp`, the four real Verilator accepted-event fixtures, the trace oracle, testing policy v3 and the current Nemotron model correction. The existing C++ driver records only the harness-selected bus and emits accepted events only when `cyc && stb && ack`; that cannot reveal a stall-time control change, unsolicited ACK, reset epoch or a second live port. The pinned neorv32 VHDL store/ACK remains signature smoke evidence and supplies no accepted-event or response-cardinality gate.

The supervisor's provisional classic edge semantics, field conventions, duplicate limitation and split-interface boundary are in [wishbone-edge-profile.md](wishbone-edge-profile.md). This is a Wrapper synthetic-fixture profile pending the main cross-tool timing decision, not a production public contract. The next **high-risk protocol prerequisite** is a bounded, opt-in pre-edge `WB_EDGE` record for the currently selected harness port. The worker may touch only `internal/soc_main.cpp` and `tests/test_accepted_bus_trace.py`, preserving byte-compatible legacy output. Its validation budget is one focused real Verilator test command covering immediate, delayed and absent ACK; no full suite. Supervisor review/acceptance and later both-port capture, pure monitor, reset fixture, directed completion and VHDL parity remain open. Production remains smoke-only.

The design/checklist checkpoint was committed as `3aefa36`. All-Run ORCA audit showed no other live worker in this Wrapper worktree, and the local OpenCode configuration lists `ic-nemotron/nemotron-3.5-super-vl` with `enable_thinking=true`, `medium_effort=false` and context 65,536. Launched the bounded, no-commit local OpenCode ticket as Dispatch `ctx_527ecb37dd28` / task `task_82f06e576601`; ORCA receipt confirmed that model and `ready` state. Diff review and focused Verilator acceptance remain pending.

## Phase-scope policy v5 review of active WRAP-01-T3 worker — 2026-11-27

Applied `/home/gabcro/Code/Processor_CI/coordination/phase-scope-policy-v5.md` immediately. The active numbered phases and `WRAP-01/02/03` roadmap tasks remain the fixed implementation denominator; the provisional profile and this edge-record ticket are internal steps under the existing WRAP-01-T3 request/ACK monitor criterion, not new phase gates. The original T3 immediate, delayed, consecutive, split-port and reset cases remain the finite acceptance set. No task was closed from this unaccepted in-progress worker diff, and production status remains smoke-only.

Read-only review of live Dispatch `ctx_527ecb37dd28` found a concrete blocker in its current test diff: the three tests parsed opt-in `WB_EDGE` lines without passing `trace_wb_edges=True` to their simulation calls. Sent precise correction through ORCA message `msg_87901ca0b347` while the worker remained live. Worker validation, final diff review and serial acceptance are pending under testing policy v3. No non-blocking change was made mandatory.

## WRAP-01-T3 selected-port edge evidence increment accepted — 2026-11-27

The Nemotron worker corrected the opt-in test calls and reported completion of its two allowed files, `internal/soc_main.cpp` and `tests/test_accepted_bus_trace.py`, without a worker commit. Supervisor reviewed the final diff: `TRACE_WB_EDGES` emits one `WB_EDGE` record per rising edge for the currently selected harness port using saved pre-edge bus fields; legacy `BUS`, `ACCEPTED_EVENT`, signature and `END_OF_SIM` paths are unchanged. Three existing real Verilator fixtures now assert immediate, delayed and no-ACK edge evidence; the fourth checks the flag-off default. `git diff --check` exited 0, and the supervisor's focused `python -m unittest discover -s tests -p 'test_accepted_bus_trace.py' -q` exited 0 with 4 tests in 21.508 s. The reviewed increment was committed serially as `955c4ba`.

This closes only the selected-port evidence step under frozen WRAP-01-T3. The response monitor, both-port and reset-epoch evidence, original T3 fixture cases and cross-tool timing decision remain open; no `protocol_pass`, directed completion, VHDL parity or CFG-02 claim follows. The active ORCA Dispatch had not yet transitioned to a settled lifecycle at the supervisor's last check, despite the worker's status report; the supervisor requested an exact-ID `worker_done` command and no further edits.

ORCA subsequently confirmed Dispatch `ctx_527ecb37dd28` / task `task_82f06e576601` as `succeeded` and `settled`. The worktree was clean after the two acceptance commits.

## WRAP-01-T3 fixed timing decision and monitor design — 2026-11-27

The main coordinator's `coordination/wrapper-wishbone-timing-decision.md` adopts the existing classic, non-pipelined edge profile for the frozen T3 synthetic fixtures and explicitly separates exposed interface count from backing memory organization. The checklist closes this design criterion; the per-port response monitor and original fixture set remain open. The Wrapper profile text was updated to reflect the decision without changing its timing rules.

Supervisor inspected the accepted `WB_EDGE` emitter, its real Verilator tests, `core/transaction_oracle.py`, and the original WRAP-01-T3 row before delegation. The next implementation-only increment is a pure parser/monitor for interleaved `WB_EDGE` lines, isolated from production validation. It will maintain one pending request and reset epoch per port, require `cyc && stb` and stable `we/addr/sel/applicable wdata` until ACK, count every presented ACK edge as one completion (including consecutive identical payloads), reject ACK without a presented request, reject an unresolved pending request at trace end, and cancel pending requests on reset. It will report first malformed or protocol failure with port/cycle; absent edge evidence remains unsupported. Completion counts are evidence for later exact expected-plan comparison, not a standalone qualification result. This follows the fixed T3 monitor criterion; it adds no gate.

Risk is **high** for bus semantics. The Nemotron microticket is confined to one new pure monitor module and one focused test file; its validation budget is `python -m unittest discover -s tests -p 'test_wishbone_response_monitor.py' -q` plus `git diff --check`. Unit traces cover immediate/consecutive, stable and unstable delay, unsolicited/missing response, interleaved ports, and reset cancellation. Real Verilator split/reset fixture validation is deferred to the T3 feature checkpoint. No full suite, GHDL or production promotion is planned for this partial increment under testing policy v3.

Committed the timing-decision/checklist update and monitor design as `8e3c6fa`. The all-Run ORCA audit found only this supervisor active in the Wrapper worktree; local OpenCode configuration confirms `ic-nemotron/nemotron-3.5-super-vl` with `enable_thinking=true`, `medium_effort=false`, context 65,536, and the CLI lists that exact model. Launched local no-commit Dispatch `ctx_725aa83c94bf` / task `task_dba93014be04` on the clean current worktree; ORCA receipt confirmed the requested model and `ready` state. Supervisor diff review, focused test evidence and serial integration are pending.

## WRAP-01-T3 monitor recovery and accepted pure increment — 2026-11-27

Nemotron Dispatch `ctx_725aa83c94bf` hit a provider output-truncation failure after two continuations before writing either allowed file. The transcript showed repeated implementation planning and no worktree diff; this is a model/context execution failure, not a failed monitor test. ORCA guarded stop returned `state=stopped`, `processAction=closed_agent_terminal` (request `31c4e09a-a53c-424a-b37e-6effeef82ffb`). Under the existing delegation escalation rule and prior context-loop history, the supervisor implemented the difficult pure state machine directly rather than reissue a broad prompt.

Accepted `436ee03` adds `core/wishbone_response_monitor.py` and a focused test file. `monitor(stdout)` parses strict `WB_EDGE` records, tracks each port's pending request and reset epoch, enforces stalled-field stability, rejects unsolicited ACK and unresolved requests, counts every presented ACK edge including consecutive equal payloads, and distinguishes absent/malformed evidence. It does not change production validation or compare a directed workload plan. At the tested worktree, `python -m unittest discover -s tests -p 'test_wishbone_response_monitor.py' -q` exited 0 (5 tests, under 0.01 s); `git diff --check` and Python compilation exited 0. This is a high-risk bus-semantics implementation increment with focused pure-unit evidence; real Verilator split/reset fixtures and the original T3 feature checkpoint remain pending. Signature success remains smoke-only.

## WRAP-01-T3 existing real-trace monitor integration ticket — 2026-11-27

Supervisor reviewed the accepted pure monitor and `tests/test_accepted_bus_trace.py`: immediate, delayed and no-ACK fixtures already enable `TRACE_WB_EDGES` and run real Verilator; the back-to-back fixture remains unflagged to check the default output. The next **high-risk behavioral** microticket edits only that existing test file. It imports `monitor`, asserts one completion at cycle 12 for immediate ACK, one at cycle 16 for delayed ACK, and a missing-response failure with no completion for the no-ACK fixture. Existing BUS, accepted-event oracle, raw edge and flag-off assertions stay intact; no new fixture, production status, checklist gate or protocol-pass claim. Validation budget: `python -m unittest discover -s tests -p 'test_accepted_bus_trace.py' -q` and `git diff --check`. Consecutive, split and reset real fixtures remain in the original frozen T3 set for the later feature checkpoint.

Committed this bounded design as `d02d9c6`. Launched local no-commit OpenCode `ic-nemotron/nemotron-3.5-super-vl` Dispatch `ctx_5440c9eb4059` / task `task_b74331f40235` in the current clean Wrapper worktree; ORCA receipt confirmed the model and `ready` state. The previous failed monitor Dispatch was stopped/released, and no other Wrapper worker was active at launch. Focused real Verilator evidence and supervisor diff review are pending.

## WRAP-01-T3 real-trace monitor increment accepted — 2026-11-27

Dispatch `ctx_5440c9eb4059` / task `task_b74331f40235` reported `worker_done` succeeded and ORCA confirmed `settled`. Supervisor reviewed its one-file diff and reran `python -m unittest discover -s tests -p 'test_accepted_bus_trace.py' -q`: exit 0, 4 real Verilator fixtures in 22.628 s; `git diff --check` exited 0. Accepted serial commit `dab8b53` asserts monitor pass and one core completion at the known cycles for immediate and delayed ACK. The real no-ACK synthetic fixture drops `cyc` after three unacknowledged cycles, so the monitor correctly reports the **earlier stalled-request `cyc` violation**, with no completion, rather than a request remaining pending at trace end. This corrected the supervisor's initial fixture assumption; no monitor or fixture was weakened. The existing accepted-event and default flag-off assertions remain. This remains a T3 test increment, not a protocol qualification or production status change.

Read-only split-path inspection exposed a concrete original-T3 blocker: `core/hdl_process.py` adds `-DENABLE_SECOND_MEMORY` as a Verilator HDL define, while `internal/soc_main.cpp` chooses `BUS_PORT` through a C++ `#ifdef` that is not passed by `-CFLAGS`. Thus the selected split data bus can be mislabeled `core`, and the C++ driver cannot observe both interfaces. The next scoped work must derive port identity from the elaborated harness and expose both bus interfaces before the frozen split-port monitor fixture can pass. This is a correction to the existing T3 split-port criterion, not a new gate.

## WRAP-01-T3 split-port edge exposure increment — 2026-11-27

Supervisor owned the difficult split instrumentation directly after the failed monitor worker and the concrete C++/HDL define mismatch. Commit `b54e2a1` adds explicit core-bus trace taps and a constant split-presence output to internal `verification_top.sv`. The C++ driver derives the selected bus's `core`/`data_mem` label from that elaborated output rather than a mismatched C++ preprocessor macro and emits a separate core `WB_EDGE` row in split mode while retaining the selected data-bus row and byte-compatible legacy records. This changes only internal harness/trace evidence, not memory organization or production validation status. High-risk compile/regression budget at this partial increment: `python -m unittest discover -s tests -p 'test_accepted_bus_trace.py' -q` exited 0, 4 real single-port Verilator fixtures in 24.077 s; `git diff --check` exited 0. Split-mode behavior is deferred to the next focused original-T3 fixture and is not yet accepted as working.

The next bounded Nemotron ticket is test-only: extend the existing Verilator helper with an explicit split HDL define, add one synthetic split `processorci_top` driving one simultaneous core and data-memory write under the existing standard immediate-ACK responder, and assert one `WB_EDGE`/monitor completion per port with correct identity and payload at the same edge. The helper must not imply separate backing storage from two interfaces. Risk is **high**, validation budget is the existing focused `test_accepted_bus_trace.py` real Verilator command plus `git diff --check`; no full suite, production result promotion or new roadmap gate. This is the originally required T3 split-port fixture.

Committed the split exposure/design notes as `b54e2a1` and `2d777d0`. The all-Run audit found no other active Wrapper worker, and the configured/available OpenCode model remained `ic-nemotron/nemotron-3.5-super-vl` with full thinking, medium effort disabled and 65,536 context. Launched local no-commit Dispatch `ctx_5c74eb2b1de0` / task `task_bff953aa586e`; ORCA confirmed that exact model and `ready` state. Split real Verilator fixture evidence and supervisor review are pending.

## WRAP-01-T3 split-port fixture accepted — 2026-11-27

Nemotron Dispatch `ctx_5c74eb2b1de0` / task `task_bff953aa586e` returned `worker_done` succeeded; ORCA confirmed it settled. Supervisor reviewed the two-file diff and independently reran `python -m unittest discover -s tests -p 'test_accepted_bus_trace.py' -q`: exit 0, **5 real Verilator fixtures in 29.703 s**; `git diff --check` exited 0. Accepted commit `004f20b` adds the original T3 split synthetic fixture and a helper switch that passes the HDL split define before C++ flags. Two simultaneous writes yield one monitor completion per exposed port at the same edge, while the byte-compatible selected accepted-event remains one `data_mem` write. The fixture uses the harness's two memory instances as stimulus but the test asserts **interface count only**, with no generalized physical storage inference. This is split trace/monitor evidence, not production protocol or directed qualification. Remaining original T3 real fixtures are reset interruption and monitored consecutive transfer; the timing decision is already closed.

## WRAP-01-T3 reset interruption stimulus and focused test design — 2026-11-27

Supervisor added a bounded test-only reset schedule to `internal/soc_main.cpp` at `cb6956f`: `TEST_RESET_AT_CYCLE` asserts reset at an even rising-edge loop index, and `TEST_RESET_RISING_EDGES` releases it on the preceding low phase after the requested number of reset edges. Existing `WB_EDGE` rows carry reset low, while legacy accepted-event emission is suppressed at a reset edge; with the environment absent, the original loop behavior is unchanged. The existing five real Verilator accepted-bus fixtures passed unchanged in 29.047 s. A read-only direct probe using the pinned delayed-ACK fixture and `14,2` reset schedule observed an unacknowledged core request at cycle 12, reset rows at 14 and 16, and one post-reset completion at cycle 24 in epoch 1; `monitor(stdout)` returned pass. This is executable supervisor probe evidence, not yet a checked-in reset regression or T3 closure.

The next bounded Nemotron assignment may edit only `tests/test_accepted_bus_trace.py`: expose the two reset environment values through `_compile_and_run` and add one method using the existing delayed-ACK processor/memory pair. Assert the pending pre-reset request, reset rows, one epoch-1 completion at cycle 24, and monitor pass. Risk is **high** for reset/bus correctness; validation budget is the focused real Verilator `test_accepted_bus_trace.py` command and `git diff --check`. No new RTL fixture, protocol matrix, production validation level or physical-storage claim is authorized. The original T3 monitored consecutive fixture remains after this reset step.

The all-Run audit found no active Wrapper worker besides this supervisor, and the available/configured OpenCode model remained `ic-nemotron/nemotron-3.5-super-vl` with full thinking, medium effort disabled and 65,536 context. Launched local no-commit Dispatch `ctx_712f14f7614e` / task `task_544c699927f3`; ORCA receipt confirmed the model and `ready` state. Focused reset fixture evidence and supervisor review are pending.

## Frozen WRAP-01-T3 feature checkpoint and closure — 2026-11-27

Nemotron Dispatch `ctx_712f14f7614e` / task `task_544c699927f3` returned `worker_done` succeeded and ORCA confirmed `settled`. Supervisor reviewed its one-file diff and independently reran `python -m unittest discover -s tests -p 'test_accepted_bus_trace.py' -q`: exit 0, six real Verilator fixture tests in 32.189 s; `git diff --check` exited 0. Accepted serial commit `6e5e31f` records the existing delayed-ACK request before reset, reset-low edges at cycles 14 and 16, and one fresh completion at cycle 24 in epoch 1. It preserves the original five fixture tests and production labels.

Supervisor then used the existing back-to-back RTL to enable edge tracing, assert two monitor completions at cycles 12 and 14 with exact addresses/masks/data, and retain the flag-off check by running the same fixture unflagged. Accepted `327eadf` after focused `test_accepted_bus_trace.py` exit 0 (six methods, 39.101 s) and diff check clean. The final T3 feature checkpoint reused the unchanged pure monitor test (5 passed) and reran the legacy real Verilator regression fixtures (4 passed in 16.884 s), both exit 0. These focused checks cover the frozen classic-profile T3 immediate, delayed, consecutive, split-port and reset cases and preserve legacy smoke output. The original `WRAP-01-T3` is **complete** at the synthetic trace/monitor level; Phase 1, M1, WRAP-01-T4 directed workload/report promotion, real-core protocol qualification and VHDL parity remain open. No `protocol_pass` or `directed_pass` is emitted by production.

## WRAP-01-T4 directed gate contract decision requested — 2026-11-27

The user limited this continuation to the next pending directed workload/report-promotion checkpoint, then Wrapper suspension. At clean `7d79ce8`, supervisor inspected the frozen T4 row, production `validate_wrapper_simulation`, the pure accepted-event oracle and response monitor, current `Memory`, the positive/extra-write synthetic fixtures, CFG-01 API decision and the RV-Bench report-contract proposal. There is no approved Wrapper-specific promotion report decision in root coordination: the audit's generic report file is explicitly proposed, while frozen T4 lists a reviewed report contract as a dependency. No production label was changed.

Concrete proposed minimal T4 boundary for main review: an opt-in classic-profile directed plan on the existing validation API, with a synthetic bus-master workload that writes a word, reads it back, writes the legacy signature, and emits a final reserved tohost write as the explicit completion event; a macro variant inserts one extra accepted write after the signature. The same generated harness and memory responder run both. On full simulator stdout, the T3 monitor must pass, the existing accepted-event oracle must match the exact independent ordered plan including read data and final tohost write, and the final tohost event must occur exactly once. A Wrapper-local result field would distinguish `unknown` (no plan), `unsupported` (e.g. VHDL lacking equivalent edge evidence), `failed` (monitor/plan/completion divergence) and `passed`. Promotion out of `smoke_only` would occur only for the passing named directed profile; plain signature successes remain smoke-only. This does not publish the shared immutable integration report, assert real-core correctness or touch Inspector. Coordinator review is needed to settle that result field/status shape before production promotion; implementation can then be scoped to the existing T4 criterion without adding a phase gate.

## Frozen WRAP-01-T4 directed checkpoint and Wrapper suspension — 2026-11-27

Main coordinator approved the proposed Wrapper-local, opt-in result boundary: `unknown`/`unsupported`/`failed`/`passed`; only the named synthetic classic workload may clear `smoke_only` after T3 monitor pass, exact independent accepted-event plan including read data, and exactly one final reserved tohost write. All no-plan, unsupported, failed, signature-only and VHDL evidence stays below that promotion boundary. This remains separate from the future shared immutable integration report and makes no real-core, VHDL-parity or general `protocol_pass` claim.

Supervisor reviewed and accepted implementation commit `6328967`. The new synthetic bus master writes `0xA1B2C3D4` to `0x20`, reads it back, writes the legacy signature at `0x3C`, then finishes with `0xC0DEF00D` at `0xFC`; the same-profile `-DINJECT_EXTRA` variant inserts one extra write after the signature. The production opt-in gate consumes full `WB_EDGE` monitor evidence and the exact ordered `ACCEPTED_EVENT` plan, checks response fields/cardinality and the final tohost completion, and returns Wrapper-local `directed_validation` evidence. The positive run passes with four accepted transfers, four monitored completions and one tohost event; the extra variant retains its signature and monitor pass but returns `directed_failed`/`smoke_only=True` at plan index 3. Legacy signature success and mocked VHDL directed requests remain smoke-only.

Risk was high for bus/memory and result-label semantics. Focused validation at the assembled worktree: `python -m unittest discover -s tests -p 'test_regression_fixtures.py' -q` exited 0 with five real Verilator tests in 28.465 s; `python -m unittest discover -s tests -p 'test_vhdl_validation_label.py' -q` exited 0 with three mocked tests; the unchanged `test_wishbone_response_monitor.py` and `test_transaction_validation.py` focused suites exited 0 with five and ten tests respectively. Python compilation and `git diff --check` passed. No full suite or real-core run was needed for this bounded synthetic feature checkpoint under testing policy v3. The T4 checklist and roadmap row are closed at the stated synthetic level; variable-latency responder, additional directed workloads, M1, shared report and language parity stay open. Per user instruction, Wrapper development is suspended after this checkpoint, with no further implementation dispatch.

## Narrow CFG-02 / 5C-2 Wrapper Step 3 exception — 2026-12-01

Main resumed Wrapper only for the ordered VHDL file/library adaptation and relevant final consumer comparison in `coordination/discover-cfg02-unblock-sequence-2026-11-30.md`; broad M1, Inspector, Phase 6 and unrelated refactoring remain suspended. The main coordinator clarified that automatic ibex CAPI selection and VexRiscv Mill selection are documented future limitations rather than CFG-02/5C-2 blockers; Discover High owns its explicit VexRiscv final native comparison and any later 5C-2 publication. Wrapper did not dispatch an implementation worker for this narrow boundary and did not change the neutral package or flat schema.

Supervisor reviewed and committed `e02d788`. `main.py` now reads flat legacy VHDL string and `{file, library}` entries without modifying their authored JSON, keeps the selected library-tagged order instead of applying dependency heuristics, and passes a parallel library list and explicit `93c` standard to the validation API. The GHDL path imports contiguous same-library source runs in their original order, then imports the generated wrapper and harness into `work`; omitted/null per-entry library falls back to explicit `work_library` or `work`. Existing string-only command shape remains unchanged. The 93c path supplies the already needed `-fsynopsys`, testbench stop compatibility and bounded runtime stop time, leaving 08 behavior intact.

The saved [CFG-02 command projection](cfg02-wrapper-final-command-projection.json) follows real pinned source preparation and wrapper rendering while stubbing unresolved core mapping and intercepting GHDL. Neutral `load_legacy` plus frozen CFG-02 input data confirms NOEL-V's 108 and ReonV's 109 authored paths, per-file library sequence, config digest and omission states exactly; their new final command projections contain 15 and 17 GHDL commands, respectively, including `--std=93c` and declared `gaisler`/`grlib`/`techmap` imports. No historical final Wrapper argv for either exists, so actual final equality is open. Neorv32 retains 20 ordered string entries; its reviewed `--work=neorv32` source plus `--work=work` harness split is four commands versus the frozen historical three-command combined `--work=work` import. The current native RV-Bench diagnostic globally groups NOEL-V/ReonV files by library, causing an authored-order divergence at index 2; Wrapper preserves the order under this task and records the cross-consumer difference for main owner review.

High-risk focused validation: a new mixed tagged/string/null-library synthetic generated wrapper compiled and ran with real GHDL 93c through the harness, reaching only its expected no-signature timeout; both library catalog files were produced and its cross-library constant assertion did not fail. `test_vhdl_executable_mapping.py` (2), `test_main_vhdl_call_capture.py` (3), `test_order_files.py` (13), `test_hdl_process.py` (4), `test_input_immutability_order.py` (7), `test_pinned_neorv32_library_gate.py` (1), `test_vhdl_validation_label.py` (3), and `test_legacy_wrapper_capture.py` (3) all exited 0; the command projection regenerated successfully; `git diff --check` and Python compilation passed. These focused checks establish this adapter/command-construction increment, not executable NOEL-V/ReonV core mapping, global CFG-02 equality, 5C-2 migration, DIS-04 publication or VHDL behavioral parity. Wrapper returns to suspension after this checkpoint.

## CFG-02 final consumer equality and unavailable dispositions — 2026-12-01

Main authorized only a narrow parallel CFG-02 final consumer comparison while Discover owns DIS-04 and the neutral package owns effective-job resolution. Supervisor inspected the original five-case API baseline, the later intercepted NOEL-V/ReonV/neorv32 command projection, archived Wrapper `08a375a`, current `main.py`/GHDL path and pinned flat configs. No production wrapper, neutral resolver, protocol, Inspector or Phase 6 code changed. The accepted neutral `resolve_job` handles v1 inputs only and does not construct Wrapper argv; the consumer comparison below uses the actual flat Wrapper paths at a common boundary.

Accepted `28e4e40` adds a reproducible one-case real-tool comparison and focused regression. From identical pinned T02x config bytes and source revision, archived `08a375a` and current `e1b54dc` both execute real `main.py` source preparation, generated-wrapper rendering and the first GHDL import in disposable output/archive directories. Seven ordered source files, `work` library, omitted `generic_map`, `--std=08`, `--latches`, `-DPIPELINED_WISHBONE`, normalized final argv and cwd are equal. GHDL 6.0.0 fails both at the same `unknown command option '--latches'`; this is equal **failed** job evidence. The generated wrapper bytes differ solely by the previously accepted `library ieee;` context clause, which is recorded in the saved [actual-job report](cfg02-wrapper-t02x-actual-job.json). No tool flag was silently dropped or reinterpreted to manufacture a pass.

For NOEL-V and ReonV, the flat configs omit `$.interface` and `$.connections`; their 108/109 ordered source/library projections remain accepted, but the prior command capture uses a stub instance and Single-interface assumption, so no reviewed actual final job exists. Ibex omits the selected `interface_sv`/`interface` and `connections_sv`/`connections`; F03x omits `connections`. Neorv32's base config omits required `generic_map` values and `connections`; the prior disposable 47-value/typed-connection candidate is executable smoke evidence only, not an authored final job. Its historical three-command `--work=work` and current four-command explicit `neorv32`/`work` split is a reviewed intentional correctness change, never labeled equal. The smallest missing reviewed inputs are explicit interface/connection plans for NOEL-V/ReonV/ibex/F03x, authored generic and connection selections for neorv32, and a frontend-specific handling decision for T02x's invalid GHDL option before an executable successful job. VexRiscv final native comparison stays with Discover.

Focused validation on the accepted comparison increment: `python -m unittest discover -s tests -p 'test_cfg02_actual_job_probe.py' -q` exited 0 (one real archived/current GHDL comparison); unchanged `test_pinned_neorv32_library_gate.py` exited 0 (one real GHDL test-only candidate), and `test_legacy_wrapper_capture.py` exited 0 (three intercepted baseline tests). The saved T02x probe regenerated with matching statuses; Python compilation and `git diff --check` passed. This closes the bounded current/frozen comparison increment, not global CFG-02, 5C-2 or DIS-04 publication. Broad Wrapper development returns to suspension with Inspector and Phase 6 untouched.

## User-authorized NOEL-V/ReonV AHB overlay execution — 2026-12-01

The user selected map-and-execute for these two cores. Supervisor traced the pinned top ports and existing RV-Bench overlay bindings: NOEL-V `gaisler.noelvcpu` uses `busw => 32`; ReonV `gaisler.leon3x` uses `clk2x => 0`. Both overlay wrappers provide the GRLIB AHB record, address/control phase, clocks, reset, IRQ and debug connections absent from the flat config. No new bindings were guessed. Accepted `6f1913f` adds a reproducible real GHDL comparison against frozen Wrapper `08a375a` and current Wrapper, using identical pinned overlay wrapper bytes and disposable patched copies of 108/109 authored sources. The [saved report](cfg02-wrapper-ahb-overlay-actual-jobs.json) records source/config/patch/wrapper provenance, normalized exact argv/cwd, return codes and outcomes; its wrapper is an existing artifact copied to the validator, not generated by `main.py`.

NOEL-V frozen makes two calls: `--std=08 --work=work` import succeeds and elaboration fails on unresolved `techmap`/`gaisler` libraries. ReonV frozen fails its first `--std=08 --work=work` import in `ahbmmux.vhd`. Current NOEL-V and ReonV make 15 and 17 commands respectively: ordered per-file `gaisler`/`grlib`/`techmap` imports, wrapper/harness in `work`, authored `93c` plus compatibility `-fsynopsys`, and `-Wno-hide`; every import and elaboration returns zero. Both bounded runs end `runtime_error` at the signature timeout. This is a reviewed intentional library/standard correction, neither equal historical argv nor signature/protocol success. The focused real-tool regression `python -m unittest discover -s tests -p 'test_cfg02_ahb_overlay_job_probe.py' -v` passed one test in 6.130 s; `git diff --cached --check` passed before commit. No broad suite ran.

CFG-02 remains open. Flat NOEL-V/ReonV configs still omit `$.interface` and `$.connections`; the current `main.py` template cannot reproduce the AHB record/phase overlay from those fields, so generated-wrapper final-job parity is unavailable. The smallest reviewed selection is an explicit pinned overlay artifact or approved equivalent adapter contract. T02x remains equal failed; neorv32's explicit source-library split remains intentional drift; ibex/F03x mapping gaps remain. This comparison does not change production schema or neutral resolver and does not authorize 5C-2 publication, behavioral qualification, broad Wrapper work, Inspector or Phase 6.

## CFG-02 explicit pinned-overlay main.py final jobs — 2026-12-01

The user authorized finishing the selected NOEL-V/ReonV current final-path gap. Supervisor accepted `95c25f3`: an explicit per-run `--vhdl-overlay` option accepts only the two previously reviewed RV-Bench AHB artifacts. Before use, `main.py` checks the processor/top pair, finds that entity in selected VHDL sources, verifies the allowlisted overlay SHA-256, and rechecks copied bytes before validation. The existing flat configs and generic wrapper template path remain unchanged when the option is absent; the option supplies the AHB record/phase wrapper rather than inventing connection expressions. Only the disposable execution config changes the pinned patch path to absolute so `build_wrapper` can check the already patched temporary Git copy.

The [real main-path report](cfg02-wrapper-ahb-main-actual-jobs.json) records both `main.build_wrapper` → `simulate_to_check` → GHDL jobs. NOEL-V (108 ordered tagged sources, 15 GHDL calls) and ReonV (109, 17 calls) each match the accepted direct current-validator job exactly in wrapper SHA, normalized final argv/cwd, per-command return code, runtime-error result, signature absence and smoke-only status. All imports and elaborations return zero; the bounded runs fail at the signature timeout. The archived frozen jobs remain 08/work compile failures; current 93c/per-file-library jobs are reviewed intentional corrections, not frozen parity. Focused validation: `test_cfg02_ahb_main_job_probe.py` passed two tests (one real GHDL comparison plus overlay SHA/core/top negative cases) in 5.831 s, `test_main_vhdl_call_capture.py` passed three unchanged legacy VHDL call-shape tests, and staged diff check passed. No broad suite, Inspector, Phase 6 or protocol qualification was performed.

Global CFG-02 stays open for ibex/F03x selected mappings, neorv32 authored generics/connections and intentional library drift, T02x's equal failed flag, and any required cross-consumer effective-job receipt; the generic GRLIB template remains unsupported without authored `interface`/`connections`. Discover High owns DIS-04 and any later publication decision. Broad Wrapper development returns to suspension.

## CFG-02 pinned ibex final Wrapper consumer job — 2026-12-01

The user authorized an ibex-only final consumer comparison. Supervisor reviewed the frozen five-case Wrapper API capture, pinned `ibex.json`, source revision `19592a1fc7ba7e85427906cd4d86b8356b91a45d`, RV-Bench `ibex.sv` overlay and Discover's accepted eight-file native lint comparison. Wrapper's `main.py` chooses truthy `files` before `sim_files`: the pinned config supplies 58 base files and eight simulation files. The reviewed overlay binds `ibex_top` instruction and data requests to separate Wrapper buses, including the existing pipelined response wiring. Commit `3c47b1a` adds an explicit per-run `--sv-overlay` for this exact ibex artifact, requiring matching processor/top, source top and pinned/copy SHA-256; default flat and string-input paths remain unchanged. It uses the dual-bus final harness indicated by those pinned overlay bytes, without guessing a connection map or editing the authored config.

The [actual main-path report](cfg02-wrapper-ibex-main-actual-job.json) runs real `main.build_wrapper` on a disposable archive of the pinned revision using the unchanged config SHA-256 `4bd90ca5fcb2b824fa41ce89616d113f8dcf261daa4e0c873edca06c55b12216` and Verilator 5.054. Preprocessing takes the 58 authored base files in order. The final compile has 65 sources after seven discovered dependencies and orderer changes, with the first base-order difference from frozen pre-discovery capture at index 30; its complete normalized argv/cwd, include paths, flags, selected wrapper SHA, return codes and outcome are saved. Verilator build and runtime both return zero, the expected signature is found, and `smoke_only=True`; no transaction/protocol pass follows. The frozen API capture was intercepted and had 58 sources, no preprocessing/discovery, no execution and no reviewed mapped `main.py` job. The current final command differs at least in seven sources and adds the root include and dual-memory CFLAGS; both carry `-DPIPELINED_WISHBONE`. Frozen/current full final equality is unavailable, not established by that API projection.

Discover's accepted `docs/evidence/cfg02-ibex/profile-comparison.json` shows exact native/Discover argv/cwd and successful Verilator 5.054 outcomes for the **eight** simulation-stage files at lint-only validation. The Wrapper job uses the **58-base → 65-final** stage and a harness build/run; Discover's `--language 1800-2023` and exclusion of `-DPIPELINED_WISHBONE` reflect its different native lint boundary. Shared config digest/revision/tool version are equal, while source stage and tool operation are intentionally consumer-specific, subject to main owner review for any shared receipt. Focused validation: `test_cfg02_ibex_main_job_probe.py` passed two tests including real Verilator build/run and SHA/core/top negative cases (21.775 s); unchanged `test_legacy_wrapper_capture.py` passed three tests (0.688 s); diff check passed. Global CFG-02 remains open for this owner disposition, F03x mapping, neorv32 authored selections/library drift, T02x's equal failed flag and the remaining consumer receipts; Discover High owns DIS-04. Broad Wrapper, Inspector and Phase 6 remain suspended.

## CFG-02 F03x/T02x narrow GHDL compatibility — 2026-12-01

The user authorized only an explicit per-run removal of the already demonstrated Verilator-only `--latches` flag for these two reviewed VHDL profiles. Supervisor selected the existing pinned F03x RV-Bench overlay because its flat config omits `connections`; the artifact supplies the instruction/data bus, clock/reset and control ties and is checked by the existing core/top and SHA-256 overlay path. T02x retains its authored connections and generated wrapper. Accepted `44590c9` adds `--ghdl-omit-verilator-latches`, rejecting other core/top pairs, absent or repeated `--latches`, and non-VHDL runs; it leaves all other authored `extra_flags` and `simulation_extra_flags` untouched. Both pinned source revisions and patches are used in disposable Git copies, with authored flat JSON bytes unchanged.

The historical [latches-only job report](cfg02-wrapper-klessydra-latches-only-jobs.json) records ordered 9/7 source paths, default `work` library, exact normalized GHDL argv/cwd, wrapper identity, return codes and failure. F03x selects the SHA-pinned overlay; frozen F03x has only an intercepted API capture because its flat config lacks mapping, so frozen mapped `main.py` equality is unavailable. T02x generated wrapper SHA equals the accepted prior current job; new normalized argv/cwd is exactly that command with `--latches` removed, an explicit intentional difference from the equal failed frozen/current historical commands. In both runs GHDL 6.0.0 stops at the **next unchanged flag**, `-DPIPELINED_WISHBONE`, returning `compile_error` on the first import. No source analysis, elaboration, runtime signature or mapping result is established at this checkpoint. This flag is separately authored in `simulation_extra_flags`; its disposition required a distinct frontend policy decision and was not silently dropped.

Focused validation: `test_cfg02_klessydra_main_job_probe.py` passed two tests, including both real GHDL first-import jobs and per-run flag rejection cases; unchanged `test_cfg02_actual_job_probe.py` passed one historical equal-failed T02x check, `test_legacy_wrapper_capture.py` passed three captured-input tests, and `test_main_vhdl_call_capture.py` passed three legacy main-call tests. Staged diff check passed; no broad suite ran. Global CFG-02 remains open for the second GHDL flag decision, ibex consumer-stage review, neorv32 authored selections/library drift, generic GRLIB template mapping and remaining receipts; Discover High owns DIS-04. Wrapper broad work, Inspector and Phase 6 remain suspended.

## CFG-02 typed Klessydra VHDL generic selection — 2026-12-01

Main approved translating only the pinned F03x/T02x authored `simulation_extra_flags=-DPIPELINED_WISHBONE` to the existing typed `PIPELINED_WISHBONE=true` Wrapper/harness generic on a separate per-run opt-in. Accepted `13b23b6` requires that exact token once under the reviewed core/top pair, preserves other flags and all default jobs, verifies the selected F03x SHA-pinned overlay and generated T02x wrapper declare the boolean generic, and forwards `vhdl_generics` into the real final harness. The saved harness evidence shows `PIPELINED_WISHBONE => true` and dual-memory ports for both. The F03x overlay path now honors its authored `interface.memory_interface="Dual"`, needed to connect its pinned dual-bus ports. After the next real compile showed T02x's authored `fetch_enable_i="1'b1"` is SV syntax in generated VHDL, the disposable execution config alone uses the exact `'1'` literal already present in the pinned T02x overlay; its generated wrapper differs from the accepted earlier current wrapper on only that line. No authored flat config bytes changed. The existing generated `clock_en_i => clk_core` binding differs from the authored `1'b1` and pinned-overlay `'1'`; it is recorded without attributing the runtime result to that difference.

The refreshed [actual main-path jobs](cfg02-wrapper-klessydra-main-actual-jobs.json) preserve the same pinned source revisions, 9/7 ordered `work` inputs and exact normalized GHDL argv/cwd/return codes. F03x imports, elaborates and reaches the expected signature at cycle 18 with `smoke_only=true`; T02x imports and elaborates, then the bounded run returns `runtime_error` at the expected-output timeout with no signature. Historical T02x frozen/current commands were equal **failed** at `--latches`; the current flag/generic and literal changes are reviewed intentional differences, not historical argv equality. F03x frozen mapped main-job evidence remains unavailable. Focused validation: `test_cfg02_klessydra_main_job_probe.py` passed three tests including both real GHDL jobs and typed translation rejection checks, unchanged `test_cfg02_actual_job_probe.py` passed its historical T02x job, `test_main_vhdl_call_capture.py` passed three legacy tests, `test_legacy_wrapper_capture.py` passed three frozen-input tests, and `test_cfg02_ahb_main_job_probe.py` passed two AHB overlay regressions; staged diff check passed. No broad suite or behavioral qualification ran.

Global CFG-02 remains open for ibex consumer-stage owner disposition, neorv32 authored selections/library drift, the T02x binding discrepancy and failed signature, generic GRLIB template mapping and remaining consumer receipts. Discover High owns DIS-04/5C-2 publication, with no publication action by Wrapper. Broad Wrapper, Inspector and Phase 6 remain suspended.

## WRAP-01 / M1 masked delayed directed profile — 2026-12-10

From accepted `6e45c93`, the supervisor chose the existing `TEST_MASKED_STORE` and fixed ACK-delay-2 Verilator fixture as the smallest next open M1 load/store and read-after-write increment. The high-risk acceptance boundary is an explicit second named synthetic profile: full write at cycle 16, byte-lane mask `0xA` overwrite at 22, readback `0x11B233D4` at 28, legacy signature at 34 and one final tohost at 40. The existing per-port response monitor, exact accepted-event and response plans, signature and final-tohost checks must all pass before that named run clears `smoke_only`; neither HDL flags nor trace content select the profile. A same-profile extra write must fail despite a passing signature. This does not qualify ISA operations, a real core, separate storage, VHDL or M1.

Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_94c02cd06ca3` / task `task_19152bab4e7b` used isolated child `wrapper-masked-directed-qwen4` from `6e45c93`; receipt confirmed model and readiness. Supervisor reviewed its four-file diff and integrated only the scoped change as `777c2df`. Worker focused real-tool command `python -m unittest discover -s tests -p 'test_regression_fixtures.py' -q` exited 0 with six tests in 37.2 s, including positive five-event promotion and negative index-4 extra-write rejection. The integrated patch is identical to the reviewed worker diff; local Python compilation and `git diff --check` passed. No broad suite ran under testing policy v3. The remaining ALU, branch/jump, full subword load/store, separate-memory, strict-mode, VHDL and response-aware reusable M1 gates stay open.

## WRAP-01 / M1 opt-in strict Verilator command policy — 2026-12-10

The next frozen strict-versus-compatibility increment is command construction only. Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_47c4a629ac83` / task `task_40ff20c58f53` launched in isolated child `wrapper-strict-flags-qwen4` from `3503a1d`; receipt confirmed exact model and readiness. It owned only `core/hdl_process.py` and `tests/test_hdl_process.py`. The supervisor reviewed the actual two-file diff against the old list and found one strict-label boundary: VHDL was silently accepted although only Verilator flags changed. The supervisor added an early VHDL rejection and a focused test before serial acceptance as `5773e87`.

The default compatibility built-in argv segment remains exactly ordered. Explicit SV `simulation_mode="strict"` removes the built-in `--no-assert`, `--bbox-unsup`, injected `SYNTHESIS`/`SYNTH`/`EN_EXCEPT`/`EN_RVZICSR` defines, `-Wno-fatal` and all built-in broad warning suppressions; it retains `-DSIMULATION`, `-Wall`, explicit caller flags and topology-specific second-memory defines. Unknown modes and VHDL strict requests fail before touching build paths. The worker's initial focused command-capture suite passed 10 tests; after supervisor correction, `python -m unittest discover -s tests -p 'test_hdl_process.py' -q` passed 10 tests in 0.004 s, Python compilation and diff check passed. No simulator ran, so this is no strict runtime/assertion claim, caller-flag safety claim, per-test status proof, VHDL parity or M1 closure. The broader frozen strictness criterion remains open.

## WRAP-02 parallel neutral stage and neorv32 final-drift evidence — 2026-12-10

Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_aca944e02de6` / task `task_e4e52f76394e` ran in isolated child `wrapper-w2-stage-projection-qwen4` from `4b71b69`, owning only `tests/test_neutral_input.py`. Supervisor reviewed and serially integrated its focused synthetic v1.1.0 test as `bf4b76f`. It checks exact simulation-stage exclusion and append order, VHDL library pairing, independent authored `source_files`, matching effective-job digests and unchanged config/source tree. Worker `PYTHONPATH=/home/gabcro/Code/Processor_CI/processor_ci_configuration_contracts/src:. python -m unittest discover -s tests -p 'test_neutral_input.py' -q` passed four tests; Python compilation and diff check passed. This is pure consumer projection evidence, not final argv or production migration.

In parallel, explicit `gpt-6-sol` Medium Dispatch `ctx_41abb8b4c39f` / task `task_b2f34f3a2db8` launched in isolated child `wrapper-w2-neorv32-drift-medium` from `4b71b69`, owning only new comparison script/test/evidence files. Receipt confirmed model and medium effort. Supervisor reviewed its saved-capture classifier and integrated it as `6d0a917` after `python -m unittest discover -s tests -p 'test_cfg02_neorv32_final_drift.py' -q` passed three tests in 0.028 s, Python compilation and diff check passed. The artifact pins matching 20-source order, config hash and source revision, and classifies the historical three-command combined `work` import versus current four-command `neorv32` source/`work` harness split as intentional. The historical command was captured only; current mapping and GHDL calls were intercepted, and authored neorv32 generics/connections are omitted. Thus executable final-job equality, CFG-02 migration, VHDL behavioral qualification and M2 remain open. No real GHDL job ran for this read-only classification.

## WRAP-01 / M1 strict assertion runtime fixture — 2026-12-10

After the command-policy increment, a direct strict real Verilator probe of the unchanged named synthetic workload stopped at five warning classes: `DECLFILENAME`, `GENUNNAMED`, `WIDTHEXPAND`, `UNUSEDSIGNAL`, and `CASEINCOMPLETE`. A diagnostic run with explicit `-Wno-fatal` reached the existing directed pass; this broad flag is not used in the accepted test. Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_d6ec5b67a782` / task `task_2a4a899e6f44` launched in isolated child `wrapper-strict-assert-qwen4` from `4b71b69`, owning only the named fixture SV/README and regression test. Receipt confirmed exact model and readiness. The supervisor reviewed and integrated its test-gated assertion sentinel as `3fa7b19`; default fixture behavior and earlier exact plans are unchanged.

The worker's focused `python -m unittest discover -s tests -p 'test_regression_fixtures.py' -q` passed seven real Verilator tests in about 51 s, and diff check passed. In the new two-run test, compatibility retains `--no-assert` and passes the four-event named directed plan; strict omits that flag, blackboxing and broad severity waiver and returns runtime error with `STRICT_ASSERT_SENTINEL` in the result. Both runs use only the five specifically reviewed synthetic warning waivers, with no `-Wno-fatal`. This is synthetic assertion-execution evidence only; real-core strict validation, full warning policy, caller flag review, VHDL parity, per-test reporting and M1 remain open.

## WRAP-02 pure typed direct-binding preflight — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_24b95c444da0` / task `task_9b21d96736b2` launched in isolated child `wrapper-typed-direct-plan-medium` from `a10d41a`; the receipt verified model and medium effort. It owned only new `core/interface_plan.py` and `tests/test_interface_plan.py`, disjoint from M1. Supervisor reviewed the actual immutable dataclasses and deterministic issue ordering, then serially accepted them as `451ced6`. Focused `python -m unittest discover -s tests -p 'test_interface_plan.py' -q` passed four synthetic tests on the integrated state; Python compilation and diff check passed. The pure preflight rejects unsupported schema/protocol/operation, malformed or duplicate ports, unknown/duplicate bindings, direction/width/role mismatch and missing required input/output endpoints. It does not extract elaborated HDL ports, represent adapters or tie-offs, run in production `main.py`, publish a shared schema/report, or close WRAP-01-T5/M2/CFG-02.

## WRAP-02 Verilator JSON top-port evidence — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_5a9a33e697bd` / task `task_5fe4989ad942` launched in isolated child `wrapper-verilator-port-evidence-medium` from `38d7303`; receipt verified medium effort. The supervisor had probed real Verilator 5.054 `--json-only` output and provided the NETLIST/MODULE/VAR/type-table shape, exact supported width cases and unknown/unsupported boundary. The worker owned only new `core/verilator_port_evidence.py` and `tests/test_verilator_port_evidence.py`. Supervisor reviewed the parser against the probed JSON and accepted `0704a6a`; on the integrated state, five focused tests using real Verilator JSON passed in 0.106 s, Python compilation and diff check passed.

The adapter selects the named elaborated top, reads primary input/output logic/bit ports and literal resolved widths, and produces the internal immutable `InterfaceSpec` only with explicit classic protocol and all port roles. Missing protocol/role is `unknown`; unsupported direction/type/override is reported without a spec; tool failure is an error. It does not infer bus protocol from names, switch `main.py`, parse VHDL, publish a shared schema/report, establish full hierarchy or M2, or change CFG-02 equality.

## WRAP-02 explicit role-topology evidence — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_16eff9d611e6` / task `task_1455003caea6` launched in isolated child `wrapper-interface-topology-medium` from `744dfec`; receipt verified medium effort. It owned only new `core/interface_topology.py` and `tests/test_interface_topology.py`. The supervisor reviewed and serially accepted the pure adapter as `7df828b`: explicit instruction and data role groups remain split-role evidence for either legacy `two_memory` value, unified-only is separate, partial roles are unknown, mixed unified/split roles unsupported, and physical storage is always unknown. This records assigned role evidence, not a complete handshake or actual pinned-core topology. Integrated focused `python -m unittest discover -s tests -p 'test_interface_topology.py' -q` passed five tests; Python compilation and diff check passed. No simulator, production selection, physical memory inference or CFG-02 publication occurred; M2 stays open.

## WRAP-02 Verilator-to-plan composition checkpoint — 2026-12-10

Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_cfc9401c2422` / task `task_337d25391a4c` launched in isolated child `wrapper-m2-port-plan-qwen4` from `744dfec`, owning only a new composition test. Receipt confirmed exact model and readiness. Supervisor reviewed and accepted the test as `739b8dc`; the integrated focused real Verilator JSON command `python -m unittest discover -s tests -p 'test_verilator_direct_plan.py' -q` passed one test in 0.068 s, Python compilation and diff check passed. An explicit instruction address/ACK binding against an elaborated synthetic top passes, 64-bit width and data-role variants fail at binding 0, and a missing port role returns unknown with no plan-ready spec. No HDL generation, pinned core, VHDL parity, production call site, shared report or M2 closure follows.

## WRAP-01 / M1 separate SV backing-store images — 2026-12-10

Qwen4 Dispatch `ctx_978c89a41a1f` / task `task_31897d5be9af` stalled after an exploratory trace probe, with no worktree diff or model output for ten minutes. Supervisor inspected its bounded transcript and clean child, fenced the Dispatch and removed that worktree; this was model/provider execution failure, not a memory test failure. The same bounded source/fixture/test scope was reissued code-first to explicit `gpt-6-sol` Medium Dispatch `ctx_51a4f531423c` / task `task_6a4348784c39` in a new isolated child from `1bf508f`. Receipt confirmed model and medium effort. The worker added `data_memory_file` as an opt-in SV split-run image for the already distinct SecondMemory, preserving omitted/default behavior and rejecting invalid one-port/VHDL use.

Supervisor review found the first synthetic fixture printed its own signature-looking line because the split harness reports legacy BUS from data_mem. This could make a signature appear without an accepted bus write. Supervisor corrected the fixture to perform a real data_mem signature write alongside the core write and updated the independent exact response and selected accepted-event plans before integration. On that corrected state `python -m unittest discover -s tests -p 'test_separate_memory_images.py' -q` passed two tests with real Verilator in 5.560 s; the same focused command passed on the integrated foundation in 5.562 s, Python compilation and diff check passed. Accepted code is `64d6c15`. Core/data reads of byte address `0x20` at cycle 12 return `0xA1B2C3D4` and `0x11223344`, respectively; both signature writes at cycle 14 are accepted, and only data_mem appears in the selected accepted-event stream. Missing data image reports setup failure. The result is still signature smoke-only; the exact monitor/oracle checks are test-side evidence for separate initialization, not ISA behavior, a named directed profile, final-state qualification or M1 closure. The accepted synthetic memory responder profile was not changed.

## WRAP-02 opt-in unknown SV controller binding guard — 2026-12-10

Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_0d61559e210f` / task `task_1f3ee7b89e36` launched in isolated child `wrapper-sv-invalid-control-qwen4` from `1bf508f`; receipt confirmed exact model. The supervisor inspected the original `generate_instance` branch that silently changed an unknown bare processor-port identifier to `None` and emitted a controller default, then reviewed the two-file worker diff. Accepted `1e8f7b9` adds an opt-in `strict_mapping=True` rejection in that exact non-adapter branch before its mutation; default generation still follows the historical fallback, explicit null/empty and expression mappings remain as before, and `main.py` does not enable strict mapping. The integrated focused `python -m unittest discover -s tests -p 'test_make_wrapper.py' -q` passed eight tests in 0.005 s, Python compilation and diff check passed. This is a narrow negative-binding prerequisite, not full typed port validation, VHDL mapping, pinned-core qualification, CFG-02 migration or M2 closure.

## WRAP-02 checked SV direct instance bridge — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_d564173b137f` / task `task_d038be7079dc` launched in isolated child `wrapper-checked-sv-instance-medium` from `9a0a053`, owning only new bridge and focused test files; the receipt confirmed model and medium effort. Supervisor reviewed and accepted `8632650`: the opt-in bridge observes one requested top with real Verilator JSON, checks a complete typed direct plan against its explicit role map and a supplied wrapper spec, confirms the first parsed module and fixed-width header agree with observed ports, then renders through the existing strict generator without implicit assignments or declarations. The positive synthetic mapping renders clock, reset and Wishbone signals; width mismatch, unknown core port and a helper-before-top source fail before rendering. The focused integrated `python -m unittest discover -s tests -p 'test_checked_sv_instance.py' -q` passed two real-Verilator tests in 0.153 s; Python compilation and diff check passed. Parameterized headers, additional source files, adapters, production `main.py`, pinned cores, VHDL and M2 closure remain open.

## WRAP-01 / M1 synthetic final-state write/readback — 2026-12-10

Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_ccf573c57867` / task `task_91ff74440ef5` ran in isolated child `wrapper-final-state-qwen4` from `58f3b1f`, owning three new fixture/test files disjoint from concurrent M2 work. The supervisor reviewed the independent exact selected-event plan and per-port response set, then accepted `85f92d2`. Positive and payload-mutated negative runs use distinct build paths, split images and real Verilator. Both return the real accepted signature and one final tohost write with production `smoke_only=true` and `directed_validation=unknown`; the positive matches five selected data-memory events and six response completions, while the negative fails the same plan at cycle-14 `wdata` and reads back the wrong word at cycle 16. The focused test passed in 11.111 s in the child and 11.249 s on the integrated foundation; Python compilation and diff check passed. This is test-side final-state evidence only, with no ISA, real-core, VHDL or M1 closure claim. The worker needed two earlier test-only corrections before its passing run; no responder or production HDL changed.

## WRAP-02 generated checked SV lint checkpoint — 2026-12-10

Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_79d3f6af152c` / task `task_80d714383fe4` ran in isolated child `wrapper-checked-sv-lint-qwen4` from `34132f3`, owning only a new focused test. The supervisor reviewed and accepted `bc45f93`: a fresh real Verilator JSON observation and complete typed plan render ten explicit connections into a minimal standalone SV wrapper, and a second real Verilator `--lint-only --top-module wrapper` invocation returns zero. Pure typed preflight negatives report exactly one width mismatch or an unknown core port plus its unbound-required-input companion; they do not compile another candidate. The focused two-test command passed in the child in 0.078 s, Python compilation and diff check passed. This is generated syntax/elaboration evidence, not runtime, pinned-core mapping, `main.py` activation, CFG-02 equality or M2 closure.

## WRAP-02 checked SV single-source digest pin — 2026-12-10

Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_5bb8d25b1777` / task `task_d4930fbde9c0` ran in isolated child `wrapper-sv-source-pin-qwen4` from `2aff06c`, owning only the checked bridge and its focused tests. Supervisor reviewed and accepted `02049f7`: an optional expected source SHA-256 is validated and compared with the single source's entry bytes before real Verilator observation, while the existing after-observation change guard remains. The exact pin renders identically to the unpinned synthetic instance; stale, malformed, non-string and non-hex pins raise before the observation spy is called and leave source bytes unchanged. The focused five-test command passed in the child in 0.229 s and after integration in 0.207 s, Python compilation and diff check passed. This is only a single-source prerequisite; config digest validation, multi-file closure, isolated candidate promotion, production `main.py`, CFG-02 equality and M2 remain open.

## WRAP-01 / M1 synthetic response-driven branch and jump — 2026-12-10

Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_b96ed3c088f1` / task `task_12576ad7c5f2` ran in isolated child `wrapper-control-flow-qwen4` from `f908a07`, owning three new fixture/test files disjoint from M2 work. Supervisor reviewed the explicit response-to-branch and response-to-jump state transitions, the independent five-event selected-port plan and the per-port response set, then accepted `d67c886` with only final newlines added. The positive real Verilator run reads condition `1` at `0x20`, taken path `0x40` returning target `0x60`, then target data at `0x60`, followed by actual accepted signature and final tohost writes; its exact plan and monitor pass. Inverting only the branch choice retains the same first response and signature/tohost, but the positive oracle fails at index 1, `addr` `0x40` versus `0x24`, while the response monitor remains valid. Both production results stay `smoke_only=true` and `directed_validation=unknown`. The focused test passed in 11.197 s in the child and 11.256 s on the integrated foundation; Python compilation and diff check passed. This is non-ISA test-side control-flow evidence, not real-core, VHDL or M1 closure.

## WRAP-02 ordered checked SV supporting sources — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_55d633f6d804` / task `task_76479cea0fc1` ran in isolated child `wrapper-sv-support-sources-medium` from `d6abea6`, owning the checked bridge and one new focused test; receipt confirmed model and medium effort. Supervisor reviewed and accepted `405d8a8`: an ordered helper SV source participates in fresh Verilator JSON observation while the selected top file remains the only parsed/rendered instance header. Real Verilator observation and lint pass for the two-file synthetic hierarchy; a missing helper returns a port-evidence error, duplicate paths fail before observation, and a changed helper is rejected after observation. The focused four-test support-source command and five-test existing checked-instance command passed in the child (0.103 s and 0.229 s) and integrated foundation (0.110 s and 0.224 s); Python compilation and diff check passed. The expected SHA-256 still pins only the top source. Full source closure, helper pins, config digests, isolated candidate promotion, production `main.py`, CFG-02 and M2 remain open.

## WRAP-02 ordered supporting SV source digest pins — 2026-12-10

Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_5750255205b3` / task `task_e827dce89daf` ran in isolated child `wrapper-sv-support-pins-qwen4` from `44f4328`, owning only the checked bridge and its support-source tests. Supervisor reviewed and accepted `36761d4`: optional caller pins align one-for-one with ordered support sources, validate each SHA-256 against its entry snapshot before real Verilator observation, and preserve the post-observation changed-source guard. A matching uppercase helper pin renders and lints the same two-file instance; wrong cardinality, malformed and stale pins fail with no observation call. Focused support-source and existing instance commands passed eight and five tests in the child (0.234 s / 0.215 s) and integrated foundation (0.232 s / 0.207 s); Python compilation and diff check passed. This does not discover the complete RTL closure, validate the canonical config digest, stage a promotable candidate, enable `main.py`, prove CFG-02 equality or close M2.

## WRAP-02 pinned ibex native top-port topology — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_79545abec158` / task `task_0b3ac2024349` ran read-only in isolated child `wrapper-ibex-topology-medium` from `c6684f9`; receipt confirmed model and medium effort. Supervisor reviewed the one-file report, independently rechecked RV-Bench/config and prepared source HEADs, config/overlay hashes, the ordered 65-file combined digest and all listed clock/reset/instruction/data port direction-width tuples against the saved real Verilator JSON. The supervisor corrected its count wording: 38 `modulesp` entries contain 29 `MODULE` entries, exactly one named `ibex_top`. Accepted [pinned report](ibex-topology-observation-2026-12-10.md) is `f1951bc`. One bounded Verilator 5.054 JSON-only elaboration returned zero with saved source flags and ordered inputs; it observed separate native instruction/data request/grant/response-valid port groups, not direct classic Wishbone `cyc/stb/ack`. Legacy `two_memory=true` does not prove physical storage separation. No wrapper build, simulation, typed production mapping, CFG-02 equality or M2 closure followed; Inspector was untouched.

## WRAP-01 / M1 synthetic response-driven arithmetic — 2026-12-10

Qwen4 `ic-qwen4/qwen4-35b-a3b` Dispatch `ctx_bac80c6c222c` / task `task_4d57c9015de5` ran in isolated child `wrapper-alu-response-qwen4` from `44f4328`, owning three new fixture/test files. Supervisor reviewed the captured operand registers, 32-bit sum expression, independent six-event plan, readback and response-monitor set, then accepted `b1bf432` with only final newlines added. The positive real Verilator run reads 7 and 11 at cycles 12/14, writes their sum 18 at cycle 16, reads 18 at 18 rather than the initial sentinel, and performs accepted signature/final-tohost writes at 20/22. Its oracle passes 6/6 and monitor passes six completions. A `+1` arithmetic mutation preserves signature/tohost and response compliance but fails the same oracle at index 2, `wdata` 18 versus 19, with wrong readback 19. Both production results remain `smoke_only=true`, `directed_validation=unknown`. Focused test passed in 10.845 s in the child and 10.918 s integrated; Python compilation and diff check passed. This is non-ISA ALU-like test-side evidence, not real-core, VHDL, reusable production promotion or M1 closure.

## WRAP-02 pinned ibex native timing boundary — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_282a58ed6ac4` / task `task_db98d0a1feaf` ran in isolated child `wrapper-ibex-native-timing-medium` from `2e369d2`, owning only the new read-only report; receipt confirmed model and medium effort. Supervisor inspected the cited pinned `ibex_top.sv`/`ibex_core.sv` lines and accepted [the report](ibex-native-interface-timing-2026-12-10.md) as `0439b62`. It separates native data request acceptance at `req && gnt` from ordered pending removal on `rvalid`, explicitly labels the two-outstanding tracker as assertion-only, and records payload/integrity/reset constraints plus unknown timing and physical storage. A bounded delayed-response positive/negative candidate adapter test is specified but not run. This does not implement an adapter, prove runtime timing, activate typed production mapping, establish CFG-02 equality or close M2; Inspector was untouched.

## WRAP-01 / M1 named split final-state response gate — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_5339fd30cdcf` / task `task_bb2cc23588e0` ran in isolated child `wrapper-named-final-state-medium` from `2e369d2`, owning the Wrapper-local directed gate, SV validation dispatch and final-state test. Supervisor reviewed the first passing diff and requested a narrow follow-up `ctx_5fb4f8fb36a2` / task `task_c3ba3e6d3f77`: response comparison mode moved from an ID branch into immutable `WorkloadPlan` data, and a captured-trace core-response mutation now fails with the selected accepted-event oracle still passing. Accepted `f684625` compares the new profile's five selected data-memory events and six per-port completions (including the independent core read). A named positive real Verilator run returns `pass/directed`, `directed_validation=passed`, `smoke_only=false`; the wrong-final-write variant retains accepted signature/tohost but returns `directed_failed` at event index 1 `wdata`, `smoke_only=true`. The unchanged unnamed fixture remains smoke-only. Supervisor ran the two-test final-state suite in 22.530 s, the seven-test existing regression fixtures in 49.778 s, Python compilation and diff check; all passed. This is explicit synthetic-only qualification, not real-core ISA coverage, VHDL parity, shared report publication or M1 closure.

## WRAP-02 pinned F03x VHDL dual-interface topology — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_bb7e29165581` / task `task_abddbbc3991b` ran read-only in isolated child `wrapper-f03x-topology-medium` from `ff7a9c7`, owning only the new report; receipt confirmed model and medium effort. Supervisor independently rechecked pinned F03x source/config/patch/overlay hashes, the selected VHDL entity port groups and overlay bindings, and the saved GHDL call return codes before accepting [the report](f03x-topology-observation-2026-12-10.md) as `3c644fb`. Raw `two_memory=false` and authored `memory_interface="Dual"` coexist with selected top instruction/data request/grant/response-valid groups and both Wrapper-facing overlay groups. The saved current GHDL job imports/elaborates/runs to signature smoke only; frozen mapped F03x main-job equality is unavailable. The overlay ties grants to requests and passes or registers external ACK as response-valid, but no classic timing or physical storage result follows. The report does not change authored config, establish typed VHDL bindings, publish CFG-02 or close M2.

## WRAP-02 pinned T02x VHDL dual/null topology — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_eaa9338f0bf5` / task `task_c61a6c492d71` ran read-only in isolated child `wrapper-t02x-topology-medium` from `15af704`, owning only the new report; receipt confirmed model and medium effort. Supervisor independently verified pinned T02x source/config/patch hashes and the unselected overlay hash, the saved generated wrapper text and three authored null `core_we/core_sel/core_data_out` values, the clock-enable binding discrepancy, and saved GHDL status before accepting [the report](t02x-topology-observation-2026-12-10.md) as `09a280c`. The selected top and generated wrapper expose dual instruction/data roles despite raw `two_memory=false`; the generated wrapper leaves the three null-backed instruction outputs unassigned while the unselected overlay drives two of them. Frozen/current historical commands were equal failed at `--latches`; the separate translated generic/literal GHDL job imports and elaborates but times out without signature. No cause is assigned to a binding, and no classic timing, physical storage, CFG-02 equality or M2 closure is claimed.

## WRAP-02 pinned neorv32 VHDL native record topology — 2026-12-10

Explicit `gpt-6-sol` Medium Dispatch `ctx_157aec20a3bd` / task `task_8bf0d03153e8` ran read-only in isolated child `wrapper-neorv32-topology-medium` from `7c74b71`, owning only the new report; receipt confirmed model and medium effort. Supervisor reviewed [the report](neorv32-topology-observation-2026-12-10.md), independently checked the config, package, CPU top, overlay and saved comparison SHA-256 values, and verified the two `bus_req_t`/`bus_rsp_t` port pairs and record members against pinned VHDL. Accepted `6fd0814` records separate instruction/data external roles despite raw `two_memory=false`; physical backing storage is unknown. Direct classic Wishbone binding to the selected CPU is unsupported by its native record ports. The historical overlay is a separate adapter, while the saved final-job library split leaves executable equality unavailable. No simulator ran for this topology report; reviewed generic/connection selections, native response timing, CFG-02 and M2 remain open.
