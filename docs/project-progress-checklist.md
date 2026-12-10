# Wrapper project progress checklist

Snapshot: 2026-12-10, accepted implementation baseline `cb68fa0`. Scope sources: [Wrapper roadmap](../processorci_wrapper_roadmap.md), [coordination evidence](wrapper-coordination.md), and [five-case legacy capture](legacy-wrapper-effective-input-baseline.md). This list records accepted results at their actual validation level; a mocked argv capture or trace oracle does **not** qualify a wrapper's bus behavior.

**How to read and maintain this:** `[x]` means the precise sub-item was accepted at the cited commit. `[ ]` means that acceptance gate remains open, even if related code exists. The Wrapper supervisor updates the affected item, commit evidence, remaining gate and snapshot HEAD after each accepted implementation or feature checkpoint. A checked prerequisite does not check its parent phase or M1–M4 milestone. Apply [testing policy v3](/home/gabcro/Code/Processor_CI/coordination/testing-policy-v3.md): focused validation for the assembled feature, broader regression at a justified milestone, and real RTL only when behavior/mapping requires it. Do not use worker self-report alone. Inspector implementation remains outside current scope.

## Phase 0 — reproducible baseline and contracts (in progress)

### Accepted groundwork

- [x] Keep authored legacy core JSON immutable during candidate generation, including failed attempts; preserve selected authored RTL order and append discovered extras in order. `f6e949d` and coordination review.
- [x] Pin synthetic known-good, compile-failing, signature-missing and signature-pass/extra-transaction fixtures with honest synthetic provenance. `dca0243`; [fixture notes](../tests/fixtures/README.md).
- [x] Freeze five representative legacy input/status projections (`ibex`, `neorv32`, `vexriscv_minimal`, `F03x`, `T02x`) and four available validation-API command lists without executing HDL. `8b679a8`, `4e9f1c6`.
- [x] Reproduce the five-case read-only validation-API capture from pinned sources with source-root/build-dir normalization; mark missing generated VexRiscv RTL unavailable and reject command drift. `6e4a25a`, `2dfb007`, `4e9f1c6`.
- [x] Capture the pinned `neorv32` `main.py` validation-call boundary and three exact mocked GHDL argv lists with 20 ordered authored RTL files. The effective library is `work` although the config declares `neorv32`; no compiler ran. `52b199e`, `3671ce0`.

### Remaining Phase 0 acceptance

- [ ] Expand the pinned corpus to supported Wishbone, AHB, AXI/AXI-Lite, unified/split memory and Verilog/SV/VHDL cases with source revision, toolchain, generated wrapper and execution evidence.
- [ ] Classify the first existing RV32I workload failure after signature success, separating wrapper, core, harness and environment evidence.
- [ ] Define versioned `InterfaceSpec`, `ConnectionPlan` and `ValidationReport` contracts, allowed ports, clock/reset, address, endian, byte-mask and completion semantics.
- [ ] Prove failed generation never changes source RTL or known-good wrapper artifacts and establish a deterministic model-free `--validate` path for existing wrappers.

## Phase 1 / WRAP-01 — behavioral qualification (in progress; M1 open)

### Accepted trace and smoke foundations

- [x] Label SV and VHDL signature success as `smoke_only`; a fixed-cycle end marker is `END_OF_SIM`, not proof of testcase completion. `146b7ca`, `0a31315`.
- [x] Emit accepted Wishbone-like bus records at active clock edges with pre-edge `cyc && stb && ack`, port identity and byte select while retaining legacy BUS output. Immediate, delayed, no-ACK and back-to-back synthetic Verilator traces were reviewed. `08a375a`.
- [x] Parse and compare an **explicit** ordered expected accepted-event plan (port, direction, address, mask, applicable data, cycle and exact count); preserve malformed and first-divergence evidence. `6d571b1`, `334d13c`.
- [x] Demonstrate that the pinned signature-pass fixture can emit an extra wrong accepted write while production still returns smoke-only; the test-side oracle rejects the extra event. `7ac0f2c`, `96a806e`.
- [x] Emit opt-in pre-edge `WB_EDGE` records for the harness-selected port while preserving legacy output; synthetic immediate, delayed and absent ACK fixtures show the expected edge evidence, and an unflagged fixture emits none. `955c4ba`; this is a WRAP-01-T3 instrumentation increment, not a response monitor or protocol pass.
- [x] Add an opt-in `ACK_DELAY_CYCLES` responder to `internal/memory.sv` while retaining the default combinational path. A real Verilator synthetic fixture checks delayed ACK timing, byte-masked readback, cancellation in the final wait cycle and negative-delay rejection. `a760879`, `bb23992`.
- [x] Forward the explicit `WRAPPER_MEMORY_ACK_DELAY_CYCLES` HDL define to both SV harness Memory instances. With delay 2, the real internal responder completes both synthetic split-port writes once at cycle 16 after stable wait edges at cycles 12 and 14. The pinned default ibex job reproduces the recorded final commands and signature smoke. `cf30f3d` and [checkpoint evidence](wrapper-coordination.md#wrap-01--m1-sv-delayed-memory-harness-accepted--2026-12-10).
- [x] Run the synthetic consecutive full write, masked overwrite and read through the real SV validator with delay 2. The read returns `0x11B233D4`, preserving both unselected lanes. All five workload requests hold `cyc` and `stb` through two wait edges and complete once each. The signature result remains smoke-only. `dc2751c`.
- [x] Reject misalignment, end-of-memory crossings and 32-bit address overflow in the opt-in strict SV Memory profile before ACK or write. A real 64-bit Verilator responder fixture accepts the last legal beat and reports distinct fatal diagnostics for invalid addresses. `f85d23c`.

### Required before behavioral or protocol pass

- [x] Settle the supported Wishbone timing profile and distinguish bus-interface count from memory-storage organization for `WRAP-01-T3`: the main coordinator's 2026-11-27 timing decision adopts the [classic edge profile](wishbone-edge-profile.md) for synthetic fixtures and keeps interface count independent of backing storage. This decision does not establish any pinned core's timing variant.
- [x] Complete frozen `WRAP-01-T3` for the decided classic, non-pipelined synthetic profile: a per-port `WB_EDGE` response monitor checks stalled fields, ACK/request pairing, unresolved and unsolicited responses, consecutive responses, and reset epochs. Real Verilator immediate, delayed, no-ACK, consecutive, split-port and reset fixtures pass focused checks. Evidence: `436ee03`, `dab8b53`, `b54e2a1`, `004f20b`, `cb6956f`, `6e5e31f`, `327eadf`. Legacy production signature validation remains smoke-only.
- [x] Verify deterministic variable latency and backpressure for the synthetic classic SV profile. Independent seeds produce different wait sequences on the two ports. Exact write/read responses match the plan, and repeated runs preserve the sequence after cancellation and idle edges. `cb68fa0` and [seeded SV memory profile](wishbone-edge-profile.md#seeded-sv-memory-wait-states).
- [x] Run the named synthetic classic directed workload with an independent exact accepted-transaction/memory-response plan and one final tohost testcase completion write; a signature-pass/extra-transaction variant fails the same gate that the positive fixture passes. Wrapper-local `directed_validation` reports `unknown`/`unsupported`/`failed`/`passed`; only this passing named profile clears `smoke_only`. `WRAP-01-T4`, `6328967`; no real-core, VHDL or shared-report qualification.
- [x] Add a second explicitly named synthetic directed profile for delayed full-word write, masked byte-lane overwrite, readback, signature and final tohost. Its five exact accepted events and responses pass the existing monitor/gate; an extra-write variant retains signature success but fails the plan. `777c2df`; this covers one load/store and read-after-write fixture, not the remaining M1 workload set or ISA behavior.
- [x] Add an opt-in SV `simulation_mode="strict"` command policy that omits the built-in `--no-assert`, `--bbox-unsup`, compatibility defines and broad warning suppressions while preserving default compatibility argv and explicit caller flags. VHDL strict requests fail early. `5773e87`; command-capture evidence only, with strict runtime and per-test status review still open.
- [ ] Add the minimum ALU, load/store, branch/jump, read-after-write, separate-memory and final-state workload set specified in the roadmap; do not infer core ISA correctness solely from Wrapper traces.
- [ ] Separate strict simulation from compatibility mode, review `--no-assert`, blackboxing, injected defines and broad warning suppressions, and retain per-test build path, timeout and status.
- [ ] Achieve equivalent VHDL/GHDL runtime evidence and report levels before claiming language parity. Current VHDL success is signature-only.
- [ ] Close M1 only when a reusable, response-aware validator rejects known broken wrappers and reports per-test evidence without treating the target signature store as full validation.

## Phase 2 — deterministic interface extraction and generation (in progress; M2 open)

- [x] Preserve legacy configured source-list precedence/order and keep authored `source_files` separate from RTL closure during current candidate generation. `f6e949d`; this is input hygiene, not typed generation.
- [ ] Extract top ports, hierarchy, resolved width/type, parameter/generic values, clocks/reset and bus role from HDL tooling rather than relying only on regex.
- [ ] Distinguish supported Wishbone, AXI/AXI-Lite, AHB and custom variants explicitly; keep unknown/ambiguous states instead of defaulting to Wishbone.
- [ ] Define and validate typed `InterfaceSpec` and `ConnectionPlan` mappings for names, direction, width, role, duplicate drivers, transformations and required/unconnected signals. `WRAP-01-T5` / M2.
- [ ] Verify actual split/unified instruction/data interface topology independently of legacy `two_memory=false` and resolve `F03x`, `T02x`, `neorv32` null/dual conflicts without silent correction.
- [ ] Generate wrappers in isolated candidate output, validate source/config digests before promotion and reproduce known-good generated wrappers under pinned inputs.

## Phase 3 — optional agent-driven creation and repair (open; M3 open)

- [ ] Remove hardcoded Ollama endpoint/model defaults from deterministic generation and provide model-neutral CLI or optional MCP tools with typed inputs/errors.
- [ ] Use bounded inspect → plan → edit → validate → diagnose/retry with minimal context, disposable worktree patches and reviewable provenance.
- [ ] Demonstrate repair of curated real mapping failures without allowing agents to alter tests/references, disable assertions or self-approve failures.

## Phase 4 / WRAP-02 — bus adapters, VHDL and nonintrusive integration (in progress)

### Accepted compatibility evidence

- [x] Resolve a synthetic neutral `core-config/v1` 1.1.0 document through the shared `resolve_job` API into a detached Wrapper input projection, preserving ordered RTL/library pairs, source provenance, selected build values and separate defines/flags. `ee66d0b`; three focused synthetic checks passed. This is a read-only CFG-02 prerequisite: production `main.py` still uses flat input, and no pinned legacy/neutral final argv equality is claimed.

- [x] Capture exact **validation-API** command shapes for four available pinned configs and classify VexRiscv generation as unavailable until its recipe runs. `4e9f1c6`.
- [x] Capture one mocked final `main.py` → GHDL validation path for `neorv32`: ordered sources, Dual-interface harness selection and effective `--work=work`. `3671ce0`; this is a call/argv prerequisite, not executable equivalence.
- [x] Drive a synthetic generic-bearing VHDL source through real `main.py` extraction, instance generation and wrapper rendering: `WIDTH => 16` and `ENABLE => true` reach the core instance, while the harness receives no core generic map. Pin the three mocked final GHDL argv lists, `-frelaxed-rules`, source order and effective `--work=work` despite declared `fixture_lib`. `fd4f640`; no compiler ran.
- [x] Preserve VHDL generic declarations after nested type parentheses in `generate_instance_vhdl`; a focused regression keeps a later boolean override, and a read-only neorv32 probe retains its final generic. `d3dae95`; parser evidence only, no GHDL run.
- [x] Carry ordered VHDL `library` and `use` source context into the rendered wrapper; pinned neorv32 now emits `library neorv32;` before its package `use`. `ac433a6`; GHDL library assignment and pinned-core executable binding remain open.
- [x] Execute a generated synthetic VHDL wrapper with GHDL: a core assertion proves `WIDTH => 16` and a later `ENABLE => true` bind at runtime, while a flipped `ENABLE` fails. `7715657`; this direct `work`-library probe does not run the final `main.py` validation harness or a pinned core.
- [x] Run the pinned neorv32 20-source generated-wrapper compiler boundary with GHDL: effective `--work=work` cannot resolve the explicit `neorv32` library, while assigning sources to `neorv32` reaches missing mandatory CPU generic actuals. `5568994`; connection inference is mocked, and neither path elaborates or runs the wrapper.
- [x] Forward an explicitly authored VHDL `work_library` from `main.py` through `simulate_to_check`: neorv32 sources import into `neorv32` and the generated wrapper/harness import into `work`; real GHDL now reaches missing mandatory CPU generic actuals. `8461dc6`; omitted libraries retain the prior default, and the frozen `--work=work` baseline command drift still needs CFG-02 reconciliation.
- [x] Reject a VHDL core with required generics lacking explicit `generic_map` values before wrapper rendering or GHDL; the pinned neorv32 base config reports `HART_ID` through `NUM_HW_TRIGGERS`. A test-only candidate with 47 explicit values from the pinned overlay reaches the next GHDL port-mapping error. `e70ee04`; catalog defaults are not silently adopted as selections.
- [x] Reject the VHDL input fallback for unmapped record/non-bit ports instead of emitting scalar `'0'`: the pinned neorv32 candidate now names `ibus_rsp_i : bus_rsp_t` before rendering. A disposable direct-port expression reaches GHDL elaboration but exposes an unbound cross-library CPU component. `b2ba956`; the expression is test-only and does not establish bus behavior.
- [x] Bind a generated VHDL core with an explicit non-`work` source library using a qualified direct entity instantiation; preserve component binding when the library is omitted or `work`. Pinned neorv32 now elaborates without the unbound-component warning under test-only generics/response expressions, and a synthetic named-library core executes with a positive/negative generic check. `6ebbac9`; pinned runtime and bus behavior remain open.
- [x] Execute the pinned neorv32 final `main.py` → GHDL `verification_tb` runtime under a disposable config with 47 test-only overlay generic values and `rsp_terminate_c` response expressions: imports/elaboration pass, then the testbench reaches its expected-output timeout and Wrapper reports `runtime_error`. `0668f60`; this is executable harness/failure classification evidence, not signature success or protocol qualification.
- [x] Render explicit named VHDL input-record members as compiler-checked aggregates and forward an explicitly authored wrapper generic map to the final harness. A disposable neorv32 candidate binds both typed responses to registered ACK/read-data muxes, connects request fields to the two existing memories and enables `PIPELINED_WISHBONE`; real GHDL reaches the expected `0x3c ← 5` store and its VCD shows a core ACK pulse, while the held-low termination candidate times out. `d0b9d48`; all 47 CPU values and connections remain test-only, and the result is signature smoke evidence rather than a transaction/protocol pass.
- [x] Consume pinned NOEL-V/ReonV ordered legacy `{file, library}` entries alongside string and null-library entries without rewriting authored JSON: preserve 108/109 frozen source paths and GHDL import order, route each contiguous run to its declared library, and pass their explicit `93c` standard. A mixed-entry synthetic generated wrapper reaches real GHDL 93c runtime. `e02d788`; the [saved final command projection](cfg02-wrapper-final-command-projection.json) intercepts tools and stubs core mapping, so it is not pinned-core executable or global CFG-02 equality evidence.
- [x] Compare one actual pinned final legacy/current Wrapper job at the same GHDL boundary: T02x's seven ordered sources, `work` assignment, absent selected generics, flags, normalized argv and cwd match between archived `08a375a` and current `e1b54dc`; both fail at invalid `--latches`. Generated wrapper text has the reviewed added `library ieee;` clause. `28e4e40` and [saved real-tool comparison](cfg02-wrapper-t02x-actual-job.json); equal failed command evidence does not close CFG-02.
- [x] Execute the existing pinned NOEL-V/ReonV AHB overlay wrappers through both frozen and current final GHDL validation APIs in disposable patched source copies. The same wrapper bytes and 108/109 ordered inputs are used on both sides; frozen `08a375a` fails compilation under `--std=08 --work=work`, while current 93c/per-file-library jobs import and elaborate, then fail the bounded signature run. `6f1913f` and [saved real-tool jobs](cfg02-wrapper-ahb-overlay-actual-jobs.json); overlay execution is not `main.py` generated-wrapper parity or behavioral qualification.
- [x] Select the two reviewed AHB overlay artifacts explicitly per `main.py` run, checking pinned SHA-256 and core/top before use while leaving flat configs unchanged. Real `main.build_wrapper` runs on disposable patched sources preserve all 108/109 ordered library entries; their final GHDL argv/cwd, wrapper hashes, return codes and bounded runtime failures exactly match the accepted direct-validator current jobs. `95c25f3` and [saved main jobs](cfg02-wrapper-ahb-main-actual-jobs.json); the generic template remains separate and signature/protocol qualification is not claimed.
- [x] Execute pinned ibex with its reviewed dual-bus wrapper selected explicitly per `main.py` run, checking core/top and SHA-256 while leaving flat `ibex.json` unchanged. Real Verilator 5.054 preprocessing selects all 58 authored base files; the final Wrapper compile has 65 sources after seven discovered dependencies and a reordered base sequence, then compiles and runs to a signature with `smoke_only=True`. `3c47b1a` and [saved actual job](cfg02-wrapper-ibex-main-actual-job.json); frozen Wrapper's 58-source API call list was intercepted only, and Discover's accepted eight-file native lint job is a different consumer stage.
- [x] Run pinned F03x/T02x through an explicit per-run GHDL compatibility choice that removes only their reviewed Verilator-only `--latches` token. F03x selects the SHA-pinned RV-Bench wrapper for its missing connection map; T02x retains its generated wrapper, whose hash and normalized argv match the prior current job except for `--latches`. Both first imports then fail at unchanged `-DPIPELINED_WISHBONE`; this is the historical one-token checkpoint, with no elaboration/runtime claim. `44590c9` and [saved latches-only jobs](cfg02-wrapper-klessydra-latches-only-jobs.json); authored flat JSON and default/other-core flags remain unchanged.
- [x] Translate exactly one authored F03x/T02x `simulation_extra_flags` `-DPIPELINED_WISHBONE` into the typed `PIPELINED_WISHBONE=true` wrapper/harness generic on a separate per-run opt-in. F03x's pinned overlay and T02x's generated wrapper declare the boolean generic, both final harnesses forward true and keep dual memory ports; the disposable T02x config converts only its invalid `fetch_enable_i` SV literal to the equivalent pinned-overlay VHDL `'1'`. Real GHDL imports and elaborations pass; F03x reaches signature smoke, T02x times out at runtime. `13b23b6` and [saved typed-generic jobs](cfg02-wrapper-klessydra-main-actual-jobs.json); neither result is protocol qualification, and frozen/current argv are intentionally different.

### Remaining WRAP-02 gates

- [ ] Capture actual generated-wrapper `main.py` argv after deterministic source preparation and mapping for representative SV and VHDL configs, then classify every difference from the API baseline. `WRAP-02-T1b`.
- [ ] Reconcile the frozen effective `--work=work` baseline against the new neorv32 source-library assignment, classify other pinned libraries and prepared-source/frontend flags, obtain reviewed selected CPU generics and typed bus connections, then prove positive/negative pinned-core memory responses and signature/transaction behavior through the final harness. `WRAP-02-T2` and CFG-02 equivalence remain open.
- [ ] Run real GHDL mapping/runtime parity only after equivalent accepted-event/response evidence exists; retain signature-only status until then.
- [ ] Audit Wishbone timing and AXI/AHB protocol adapters, explicit unsupported protocols, byte versus word addresses, 32/64-bit widths/masks, reset and separate/unified memories using independent protocol fixtures.

## Phase 5 / WRAP-03 — ProcessorCI Tests and consumer handoff (open)

- [ ] Define stable test manifests (ISA requirement, image, layout, completion, reference and timeout) and run a representative qualification subset through the Wrapper simulator.
- [ ] Publish an immutable integration report tied to authored input, source and effective-job digests, commands, artifacts, transaction evidence and per-test status. `WRAP-03-T1`.
- [ ] Distinguish mapping, bus, harness/environment, core behavior and unknown failures only when evidence supports the classification; preserve first-failure trace for later repair.
- [ ] Deliver a typed handoff to NTV, Inspector and Tests after shared report-contract decisions; reject stale digests. Inspector implementation remains outside this work.

## Phase 6 — reproducibility and qualification (open)

- [ ] Pin real representative core revisions, tools, seeds, wrappers, memory images and status reports beyond the current synthetic/API capture set.
- [ ] Maintain CI tiers for quick unit/schema checks, simulator protocol checks, selected core integration and broader benchmark on demand; use risk-based testing rather than full-suite runs per micro-task.
- [ ] Validate negative wiring mutations and benchmark known-good versus known-bad wrappers under the same supported protocol profile.
- [ ] Establish stage resource limits, reproducible cache keys, documented manual/agent modes and artifact promotion policy.

## Phase 7 — optional advanced scope (open)

- [ ] Multi-core/SoC boundaries, multiple clocks/reset domains, complex/burst buses, FPGA hardware qualification and multi-tool agent planning as demand justifies. No current completion claim.

## Shared configuration migration gates (open)

- [ ] `CFG-02`: compare final effective Wrapper source selection, flags, VHDL generics/library and wrapper argv against legacy behavior before a production consumer switch. T02x frozen/current historical `--latches` jobs are equal **failed** (`28e4e40`); the reviewed current flag-to-generic translation (`13b23b6`) deliberately differs, imports/elaborates, then times out without signature. F03x's pinned-overlay current job imports/elaborates and reaches signature smoke under the same typed translation; a frozen mapped main job remains unavailable. NOEL-V/ReonV explicit-overlay jobs differ intentionally from frozen 08/work and time out, while ibex succeeds as signature smoke with 58-base → 65-final Wrapper sources versus eight-file Discover lint; owner stage/flag disposition remains. T02x's generated `clock_en_i` binding conflicts with its authored constant and pinned overlay, neorv32 still lacks authored selections/library parity, generic GRLIB template mapping and other consumer receipts remain open. No global gate or DIS-04/5C-2 publication claim.
- [ ] `WRAP-01`: separate memory organization from bus-interface count, retain explicit null bindings and validate typed topology/ports after CFG-01/02 contract decisions.
- [ ] `WRAP-02`: move timeout/program/backend policy into a reproducible effective job while preserving legacy compatibility and nonintrusive integration.
- [ ] `WRAP-03`: publish the reviewed integration report and typed consumer reference only after behavioral/report acceptance. No Inspector edits in this phase.
