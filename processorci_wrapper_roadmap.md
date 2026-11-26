# ProcessorCI Wrapper — Development Roadmap

**Status:** Active plan; implementation and evidence tracked in `docs/wrapper-coordination.md`
**Reviewed:** 2026-11-26
**Repository:** https://github.com/LSC-Unicamp/processor_ci_wrapper
**Related:** [ProcessorCI Discover](https://github.com/LSC-Unicamp/processor_ci_discover), [ProcessorCI Tests](https://github.com/LSC-Unicamp/processor_ci_tests), ProcessorCI Controller, ProcessorCI Inspector and NTV

> Original objectives and task IDs are retained. Findings below were reconciled against this worktree on 2026-11-26. Test status and fixture provenance are recorded separately; a signature store proves only smoke behavior.

## 1. Objective

Move from **one-shot LLM-assisted port mapping plus a fixed signature smoke test** to a **reproducible, validation-driven integration workflow**:

1. Identify and describe the core's real interface and runtime requirements.
2. Generate a standardized ProcessorCI wrapper from a **typed, verified interface specification**.
3. Compile, simulate and validate meaningful memory and processor behavior under realistic conditions.
4. Diagnose failure with actionable evidence.
5. Permit a configurable coding agent to propose *bounded* changes, then automatically revalidate them.
6. Export the wrapper only with an accurate validation level, report and provenance.

**Design principle:** The LLM/agent proposes hypotheses and changes; deterministic tools, HDL compilers, protocol checks and execution tests decide whether a configuration is acceptable. Compilation and one signature store are not proof of correct integration.

## 2. Current implementation: confirmed findings

| Priority | Location / observation | Gap and impact | Action |
|---|---|---|---|
| P0 | `internal/memory.hex` contains an `ADDI`, NOPs and one `SW` to address `0x3c` | Only a narrow instruction/data path is exercised | Replace sole pass gate with layered test suites |
| P0 | `internal/soc_main.cpp` prints target-address writes and `core/hdl_process.py` accepts the expected address/data | The pass condition does not require complete execution, checking all transactions, or correct memory response timing | Track transaction acceptance/completion, require expected ordered results and explicit completion |
| P0 | `internal/memory.sv` uses combinational `ack_o = cyc_i && stb_i` and wraps addresses modulo memory size | No stalled/late responses, no invalid-address detection | Add strict, configurable-latency memory responders and monitors |
| P0 | `core/make_wrapper.py` replaces unresolved signal mappings with constants and heuristically ties unused core inputs high/low | A wrong map may still compile and reach the signature | Require port-by-port direction, width, semantic, and ownership validation; flag unsafe tie-offs |
| P0 | `core/hdl_process.py` passes `--no-assert`, `--bbox-unsup` and many warning suppressions to Verilator | Important mistakes and unsupported constructs can be hidden | Introduce strict validation profile and explicit, reviewable exceptions |
| P0 | `main.py` writes discovered `files` into the source config before the generated wrapper is validated | Failed attempts can mutate the canonical config | Write only to a candidate/workspace; promote atomically after validation |
| P1 | `core/__init__.py` hardcodes a remote Ollama URL; CLI default is `qwen3:14b`, helper defaults use `qwen2.5` | Model/backend choices are coupled to the tool and become stale | Remove direct Ollama calls from the main flow; introduce agent-independent interfaces |
| P1 | `core/interface_resolve.py` parses free-form text/JSON and retries up to 3 times | Repeating prompts is not structured diagnosis/repair | Use typed schemas, static evidence, and bounded agent repair loops |
| P1 | `core/interface_resolve.py` falls back to a Wishbone prompt for other bus types; generator has separate adapter options | Potentially unsupported AXI-Lite/Avalon/Custom mapping can look plausible | Make protocol support explicit; fail or request adapters when unsupported |
| P1 | `main.py` derives `second_memory` from interface classification | Source config `two_memory` defaults are not sufficient to express actual topology | Validate and reconcile observed topology with config; Wrapper owns correction |
| P1 | `main.py` unions file lists via `set` and later sorts heuristically | Can lose original ordered-build intent or mix incompatible revisions | Preserve build-target source provenance and deterministic ordering |
| P1 | Pre/post-processing uses regex/token heuristics for HDL ports and expressions | Parameterized, packed/structured, mixed HDL ports are brittle | Introduce structured port/interface extraction with parser/elaborator evidence |
| P2 | The Verilog and VHDL verification harnesses are separate | Possible validation semantic drift between languages | Share testcase definitions and expected behavior across backends |
| P2 | `tests/` now contains patch, pre-script, HDL process and generator unit tests, but no pinned good/bad behavioral corpus | Existing tests do not establish bus correctness | Add pinned behavioral fixtures and simulator coverage |
| P2 | Source patch support temporarily applies a patch in a Git working tree | Needs stronger isolation for automated agent modifications | Use disposable worktrees/containers and reviewable patch artifacts |

**Source anchors (public `main` as reviewed):**
- [Generation and config mutation](https://github.com/LSC-Unicamp/processor_ci_wrapper/blob/main/main.py)
- [LLM connection logic](https://github.com/LSC-Unicamp/processor_ci_wrapper/blob/main/core/interface_resolve.py)
- [Ollama client](https://github.com/LSC-Unicamp/processor_ci_wrapper/blob/main/core/__init__.py)
- [Wrapper connection heuristics](https://github.com/LSC-Unicamp/processor_ci_wrapper/blob/main/core/make_wrapper.py)
- [Signature validator](https://github.com/LSC-Unicamp/processor_ci_wrapper/blob/main/core/hdl_process.py)
- [Test program](https://github.com/LSC-Unicamp/processor_ci_wrapper/blob/main/internal/memory.hex)
- [Verilator driver](https://github.com/LSC-Unicamp/processor_ci_wrapper/blob/main/internal/soc_main.cpp)
- [Memory model](https://github.com/LSC-Unicamp/processor_ci_wrapper/blob/main/internal/memory.sv)

### 2.1 Avoid conflating core and wrapper correctness

A generated wrapper can fail RV32I tests because of (a) wrapper wiring/protocol behavior, (b) the core itself, (c) an unsuitable build/ISA profile, or (d) the ProcessorCI test harness. A roadmap must make failures **attributable** rather than assuming every downstream test failure proves the wrapper is wrong. Pair bus-level checks with a reference/native testbench or already-known-good wrapper whenever possible.

### 2.2 Scope boundaries

- **Discover:** picks the HDL top, build files/flags, parameters, and candidate configs. It can preserve failed configs for agent repair.
- **Wrapper:** resolves and adapts the core's *actual* clock, reset and memory interfaces, produces `processorci_top`, and validates integration behavior.
- **ProcessorCI Tests:** owns architectural tests, ISA test corpus and hardware test execution. Wrapper reuses selected directed workloads as a qualification gate rather than maintaining a divergent full ISA suite.
- **NTV/Inspector:** complementary trace verification and characterization; optionally provide evidence when diagnosing errors, but are not prerequisites for the first milestone.

## 3. Target architecture

```text
Discover candidate config + pinned RTL repository
                        |
             Input/schema validation
                        |
        HDL interface & dependency extraction
                        |
        Typed InterfaceSpec + evidence
                        |
        Deterministic wrapper generation
                        |
       Compile + structural/protocol checks
                        |
          Behavioral validation matrix
                        |
             Structured diagnostics
                        |
               PASS? ---- Yes ---> qualified wrapper + report
                  |
                  No
                  v
       Optional agent harness (MCP tools)
         inspect -> propose patch -> test
                  |
          bounded retries and limits
                  |
         PASS? -> yes: qualified candidate
                  |
                  No: preserved failed candidate
```

**MCP is a tool protocol, not an agent.** The agent harness (such as a coding agent) decides how to use typed tools. The Wrapper package provides deterministic functions/CLI and optionally an MCP server that exposes them. It should not embed one specific model, provider or agent runtime.

Proposed internal data types:

- `WrapperInput`: config schema version, source revision, selected top, source lists, build defines, parameterization, ISA assumption/provenance.
- `InterfaceSpec`: interfaces, roles (`instruction`, `data`, `unified`), protocol/version, port name/direction/width, address unit, handshake semantics, reset polarity, clocks, masks, optional controls, uncertainties and evidence references.
- `ConnectionPlan`: validated mappings and required adapters, resets/tie-offs, memory topology, changes relative to defaults.
- `WrapperCandidate`: generated HDL, source mapping, approved patches and provenance.
- `ValidationReport`: per-test result, failures, transaction trace, compilation commands, seeds, simulator versions, status level.

No unsupported signal connection should quietly become an unreported constant. Any forced tie-off needs documented reason, width and proof that it is safe for the chosen core configuration.

## 4. Roadmap phases

### Phase 0 — Baseline and contracts (P0, prerequisite)

**Goal:** Preserve the current behavior and measure the gap before changing code.

- [ ] Inventory a curated core corpus (e.g., verified Wishbone, AHB, AXI/AXI-Lite, unified and split memories, Verilog/SV, VHDL, successes and known failures).
- [ ] For each fixture, pin commit/config/toolchain, save current generated wrapper and execution reports.
- [ ] Record which existing RV32I tests fail after the wrapper passes the signature; classify first failing operation and capture bus transaction traces.
- [ ] Define `InterfaceSpec`, `ConnectionPlan`, `ValidationReport` schemas with schema versions and compatibility rules.
- [ ] Document allowed ports/clock/reset, memory address conventions, endianness, mask semantics and controller expectations.
- [ ] Ensure failure does not modify canonical configs, source RTL or known-good wrapper outputs.
- [ ] Establish a deterministic, model-free `--validate` mode for existing wrappers.

**Acceptance:** Reproducible failure baseline and strict input/output contract; old configs still load with explicit compatibility defaults.

### Phase 1 — Replace the signature-only pass gate (P0, highest priority)

**Goal:** Reject wrappers that compile and print the signature but mishandle normal transactions.

**1A. Protocol-focused tests with synthetic bus master/core stubs**

- [ ] Test mapping from each core-facing protocol to ProcessorCI Wishbone independently of core ISA functionality.
- [ ] Assert stable address/control/data while waiting for completion where required by the protocol.
- [ ] Check one response per request, no lost/duplicated transactions, and no unsolicited writes.
- [ ] Verify read and write direction, byte enables, data lane order, alignment/address scaling, and data widths (32/64 where applicable).
- [ ] Test consecutive reads/writes, alternating directions, no idle bubbles when allowed, and deassertion after response.
- [ ] Test reset before, during and after outstanding requests; no stale responses or stale write enables.
- [ ] Use protocol-specific monitors: Wishbone, AXI/AXI-Lite channels, AHB phases, and custom adapters as supported.

**1B. Realistic memory responder**

- [ ] Replace or complement zero-latency ACK with configurable deterministic response delays (e.g., 0, 1, 2, 5, 10 cycles).
- [ ] Include random but seeded wait states/backpressure, configurable per memory port.
- [ ] Reject or explicitly flag out-of-range and misaligned accesses; do not silently wrap addresses in strict mode.
- [ ] Check byte/halfword/word read and write masks, subword positioning and expected store data.
- [ ] Support separately initialized instruction and data memories, and unify them where the topology demands it.
- [ ] Track requests and completions at clock edges; avoid treating `cyc && stb` alone as a completed transaction.
- [ ] Emit compact machine-readable transaction logs and optional VCD/FST waveforms.

**1C. Processor workloads (small and deterministic)**

- [ ] Keep the current `ADDI` -> `SW` smoke test as `smoke_signature`, *not* final certification.
- [ ] Add ALU/data dependency sequences (ADD, ADDI, SUB, shifts, logical operations).
- [ ] Add `LW`, `LB`, `LBU`, `LH`, `LHU`, `SW`, `SB`, `SH` workloads with known expected memory state.
- [ ] Add forward/backward branches, JAL/JALR, branches taken/not taken, loop completion.
- [ ] Add read-after-write, repeated accesses, and data independent from instruction memory.
- [ ] Add nonzero instruction base/PC relocation where supported, to detect address aliasing/scaling errors.
- [ ] Add explicit completion protocol (`tohost`, signature range, or bounded trap/exit) and per-test expected outputs.
- [ ] Verify final memory/register-visible results, not just one observed bus write.

**1D. Simulator parity and strictness**

- [ ] Use actual compiled Verilator simulation and GHDL runtime, not lint as the success definition.
- [ ] Remove blanket `--no-assert` in strict mode; treat simulator assertions as failures unless specifically waived and explained.
- [ ] Review `--bbox-unsup`, globally injected defines (`SYNTHESIS`, `SYNTH`, `EN_EXCEPT`, `EN_RVZICSR`) and warning suppressions one by one.
- [ ] Separate strict validation mode from compatibility mode required by problematic external cores.
- [ ] Make each testcase run with its own timeout, build path, memory image and structured status.

**Acceptance:** Previously known signature-passing but broken wrappers fail the appropriate behavioral test. A wrapper cannot be labeled fully validated based solely on one signature.

### Phase 2 — Deterministic interface extraction and generation (P0/P1)

**Goal:** Make automatic wiring correct-by-construction where possible.

- [ ] Parse/elaborate top-level port lists and hierarchy with established HDL tooling instead of relying only on regex.
- [ ] Extract direction, resolved width, type, parameter/generic values, clock and reset domains, bus master/slave roles.
- [ ] Detect interface variants explicitly (Wishbone, AXI4, AXI4-Lite, AHB-Lite, other supported/custom).
- [ ] Keep `unknown/ambiguous` when evidence is insufficient; never silently treat unknown protocols as Wishbone.
- [ ] Separate protocol detection from precise signal mapping and adapter selection.
- [ ] Implement deterministic rules for standard bus conventions, and use agent reasoning only for ambiguous/nonstandard ports.
- [ ] Validate every mapping against legal names, resolved widths, signal directions, role and duplicate drivers.
- [ ] Represent common transformations as *typed operations* (invert reset, slice/extend data, shift word address, map byte enables) rather than free-form HDL expressions.
- [ ] Identify instructions/data interface ownership, avoid swapping the two, and reconcile with `two_memory` metadata.
- [ ] Make `two_memory=false` a backwards-compatible default from Discover, **not authoritative proof**: Wrapper must detect and correct actual split memory topology.
- [ ] Handle valid unconnected optional signals via documented, validated defaults; reject unknown required connections.
- [ ] Preserve original source-list order/build profile evidence and work in an isolated output directory.
- [ ] Support reusable, versioned adapters and templates rather than generating new arbitrary bus protocol RTL each run.

**Acceptance:** Standard interfaces produce correct connection plans without AI; invalid or ambiguous ports trigger actionable errors instead of guessed wiring.

### Phase 3 — Agent-driven creation and repair via MCP (P1)

**Goal:** Replace one-shot Ollama prompts with a controlled inspect/modify/validate loop.

**Architecture**

- [ ] Remove the hardcoded Ollama endpoint, embedded `send_prompt` dependency and outdated model defaults from the core generation path.
- [ ] Add a model/provider-neutral agent interface; allow external agent harnesses to operate Wrapper through CLI or MCP.
- [ ] Expose deterministic tools with JSON schemas, structured errors and stable resource identifiers.
- [ ] Prefer **one bounded repair agent** first. Add specialized interface/protocol/debugger agents only if experiments justify complexity.
- [ ] Have agents generate `ConnectionPlan` edits, template changes or patch artifacts rather than unfenced prose/code blocks.
- [ ] Pass minimal, relevant context: selected top, parsed interface, source references, config, adapter spec, last error, bus trace and applicable test cases.
- [ ] Use distinct `inspect -> plan -> edit -> validate -> diagnose -> retry` steps with traceable reasoning summaries and tool actions.
- [ ] Apply explicit limits: time, tool calls, context size, build resources, retries and budget.
- [ ] Run edits in disposable worktrees/container sandboxes; no unreviewed edits to canonical RTL, test or reference outputs.
- [ ] Do not allow changing expected test values or disabling failing assertions as an acceptable repair.
- [ ] Make all accepted patches reviewable with before/after diff, provenance and validated test evidence.

**Proposed MCP tools** (names illustrative)

| Tool | Capability | Expected output |
|---|---|---|
| `inspect_project` | Read pinned config, top/module hierarchy, dependency data | Structured project summary |
| `inspect_interface` | Resolve HDL ports, parameters, directions, widths | `InterfaceSpec` + evidence |
| `list_adapters` | Show available protocol adapters and capabilities | Adapter specs |
| `propose_connections` | Validate typed port mapping against contract | `ConnectionPlan` + errors |
| `render_wrapper` | Generate deterministic wrapper candidate | Candidate ID and source paths |
| `compile_wrapper` | Run Verilator/GHDL build | Tool commands and diagnostics |
| `validate_wrapper` | Run selected simulation test matrix | `ValidationReport` |
| `inspect_trace` | Summarize transactions, failing invariant, waveform location | Failing cycle and signals |
| `apply_candidate_patch` | Apply bounded, auditable change in sandbox | Diff and new candidate ID |
| `compare_candidates` | Compare configs, mappings, tests and provenance | Structured diff |
| `export_qualified_wrapper` | Promote only a passing candidate | Versioned artifact bundle |

**MCP is optional:** all tools should also be callable directly from Python/CLI, so local scripting and CI work without an agent or remote server.

**Acceptance:** The agent demonstrably fixes a defined subset of initially failing wrapper cases while preserving regression test passes; every action is reproduced from logs, and failures remain diagnosable without an agent.

### Phase 4 — Bus adapters, memory topology and parameterization (P1)

**Goal:** Make the interface behave correctly for real processor memory systems.

- [ ] Audit Wishbone adapters and direct mappings against cyc/stb/ack/we/sel and supported timing modes.
- [ ] Audit AXI4 and AXI4-Lite read/write channel independence, response validity, `READY/VALID` stability, address/data ordering, burst/last behavior where applicable.
- [ ] Audit AHB-Lite pipelined address/data phases, `HREADY` and response handling.
- [ ] Explicitly classify Avalon, Custom and other protocols as supported/partial/unsupported; no silent Wishbone fallback.
- [ ] Correct `two_memory` based on interface roles and verified separate/unified behavior; document what happens with a shared backing memory and separate ports.
- [ ] Support instruction/data memory widths and masks independently; define 64-bit to 32-bit bridge semantics where required.
- [ ] Distinguish byte addresses from word indices; configurable reset PC, memory base, endianness, aligned/unaligned accesses.
- [ ] Handle clock/reset polarity and synchronous/asynchronous reset expectations; clock gating/enables and startup sequencing.
- [ ] Make test harnesses protocol-independent where possible; separate transaction monitors from memory models.
- [ ] Add adapter unit tests with a synthetic master/slave independent of any RISC-V CPU.

**Acceptance:** Each declared supported adapter passes protocol-level acceptance tests across supported widths, topologies and stall patterns. Unsupported features fail explicitly.

### Phase 5 — Tight integration with ProcessorCI Tests (P1/P2)

**Goal:** Catch failures earlier using the existing directed suite without misattributing CPU ISA bugs to wrapper wiring.

- [ ] Define a machine-readable test manifest consumed by Wrapper and ProcessorCI Tests: test name, ISA requirement, compiled image, memory layout, completion rule, reference, timeout.
- [ ] Reuse representative RV32I basic tests in simulation as a **qualification subset**, not duplicate the full test ownership.
- [ ] Include `march` from config as a compatibility default (e.g., `rv32i`) but record whether it is assumed or confirmed, and select tests only from explicitly applicable features.
- [ ] Ensure the same program image and reference state can run with both Wrapper's simulator and the ProcessorCI hardware test runner, accounting for platform-specific completion methods.
- [ ] Add optional differential checks: known-good native testbench/known-good wrapper or NTV/Spike comparison if a reliable trace source exists.
- [ ] Separate test outcomes into `wrapper_mapping`, `bus_protocol`, `harness_or_environment`, `core_behavior`, `unknown` where evidence allows; do not infer an unsupported root cause.
- [ ] Add artifact handoff to FPGA/Controller tests as a later promotion stage; no FPGA requirement for a simulation-level qualification.
- [ ] Preserve test traces and first-failure details to feed automated agent repair.

**Acceptance:** At least a defined small subset of RV32I workloads succeeds through simulation for a known-good core/wrapper pair, and known mapping defects are rejected before full test suite execution.

### Phase 6 — Quality, benchmark and reproducibility (P2)

**Goal:** Make improvements measurable and sustainable across heterogeneous cores.

- [ ] Add unit tests for parsers, schema validation, connection plan validation, `two_memory` reconciliation, format rendering and error classification.
- [ ] Add golden wrappers for one or more of each supported bus/language and tests for generated output changes.
- [ ] Include negative tests: swapped memory ports, inverted reset, wrong read-data direction, byte lane swap, forced ACK, ignored stalls, missing request deassertion.
- [ ] Add mutation testing of wrapper wiring to quantify which mistakes validation catches.
- [ ] Pin tools/container versions, source revisions, seeds, generated scripts, tested memory images and status reports.
- [ ] Build CI tiers: quick lint/schema/unit tests; simulator protocol tests; selected core integration; broad benchmark nightly/on demand.
- [ ] Establish per-stage wall-time, CPU/memory limits and caching with reproducible cache keys.
- [ ] Document manual and agent modes, expected failure classes, provenance, and the promotion procedure.

**Acceptance:** Reported gains are reproducible across a pinned core corpus, without regressions on known-good wrappers.

### Phase 7 — Optional advanced capabilities (P3)

- [ ] Multi-core and SoC integration: identify and expose correct processor boundaries, not peripheral-only tops.
- [ ] Multiple clocks, reset domains, privilege/debug interrupts and more sophisticated system startup.
- [ ] Wider and more complex buses, bursts, caches, reorder behavior and protocol-conformance tests as demand justifies.
- [ ] FPGA-backed hardware-in-the-loop wrapper qualification and automated pin/clock constraints.
- [ ] Agent planning across Discover's preserved failed configs and Wrapper's integration failures, while preserving repo ownership boundaries.

## 5. Validation levels and promotion policy

Use **explicit levels** rather than one boolean `is_valid`:

| Level | Meaning | Mandatory evidence |
|---|---|---|
| `generated` | Wrapper HDL exists | Schema-valid input and resolved candidate ID |
| `elaborated` | HDL compiles and resolves instances | Strict compile report and warnings/waivers |
| `smoke_pass` | Basic processor reaches an expected store | Minimal fixed program completion |
| `protocol_pass` | Adapter/wrapper bus contract is checked | Protocol tests including stalls, masks, reset, repeated transactions |
| `directed_pass` | Representative supported ISA workloads finish | Per-test output/reference and completion checks |
| `suite_pass` | Defined ProcessorCI Tests subset/full selected suite passes | Test manifest and report |
| `hardware_pass` | Optional Controller/FPGA integration pass | Board/firmware/runtime evidence |

**Promotion rules**:

1. Each level implies only tests explicitly passed; don't infer ISA correctness from protocol success.
2. The threshold for automatic promotion to the production ProcessorCI wrapper index should initially be `protocol_pass` **and** `directed_pass` for the declared profile, unless an explicit, versioned exception is reviewed.
3. A candidate's failed/unknown tests stay visible even if a subset passes.
4. Store results per simulator, language, memory topology, and target config; do not collapse different versions into one ambiguous status.
5. The agent may improve candidates but cannot decide acceptance by itself.

## 6. Test matrix (minimum viable qualification)

| ID | Target failure | Test stimulus | Pass requirement |
|---|---|---|---|
| T01 | Wrong reset/polarity | Hold reset, release, reassert | No pre-reset writes; legal restart |
| T02 | Wrong fetch address scaling | Execute at configured base, alternate base where supported | Correct instruction addresses and completion |
| T03 | Incorrect write-data path | Several distinct `SW` patterns | Exact data and address for each accepted transaction |
| T04 | Incorrect read path | Seeded `LW` from data memory | Correct loaded result and subsequent store |
| T05 | Missing byte masks | `SB`/`SH`, adjacent lanes, preserved bytes | Exact byte-level final memory state |
| T06 | Branch/jump execution path | Forward/backward branch, JAL/JALR | Expected ordered completion and no unexpected writes |
| T07 | Missing ACK stability | Fixed 1/2/5-cycle response delays | No dropped/duplicated transaction; correct completion |
| T08 | Backpressure | Random seeded 0–10-cycle stalls | Identical architectural/memory results |
| T09 | Wrong dual-memory connection | Fetch and data access independently | Independent instruction/data traffic and expected results |
| T10 | Erroneous tie-off/port mismatch | Intentionally wrong connection mapping | Structural or protocol test fails |
| T11 | Back-to-back transactions | Burst of alternating R/W | Ordered, nonduplicated results |
| T12 | Invalid addressing / aliasing | Out-of-range address and nonzero base | Explicit error or prescribed behavior, no silent alias |

For split memory cores, distinguish structural separation of **ports** from logical separation of **address space/backing storage**; the fixture must define whether memory contents are shared or independent.

## 7. Structured output example

Directory proposal:

```text
wrapper_runs/<processor>/<run_id>/
├── input_config.json
├── interface_spec.json
├── connection_plan.json
├── wrapper_candidate.sv       # or .vhd
├── validation_report.json
├── diagnostics.json
├── logs/
│   ├── compile.log
│   ├── protocol.log
│   └── directed.log
├── traces/
├── patches/                   # optional agent patches
└── manifest.json              # commit hashes, tools, seeds, timing
```

Proposed `validation_report.json` excerpt (example, not an observed result):

```json
{
  "schema_version": "1.0",
  "processor": "example_rv32",
  "candidate_id": "candidate-002",
  "status": "failed",
  "highest_passed_level": "smoke_pass",
  "source_revision": "<pinned-git-commit>",
  "profile": {
    "march": "rv32i",
    "march_provenance": "config_default",
    "two_memory": true,
    "two_memory_provenance": "interface_verified"
  },
  "tests": [
    {"name": "smoke_signature", "status": "passed"},
    {
      "name": "load_word_stalled",
      "status": "failed",
      "category": "bus_protocol",
      "seed": 42,
      "first_failing_cycle": 87,
      "reason": "Request address changed before acknowledgement",
      "trace": "traces/load_word_stalled.vcd"
    }
  ],
  "agent": {
    "attempts": 0,
    "patches_applied": []
  }
}
```

No single `pass` boolean should replace per-stage and per-test evidence.

## 8. Implementation touchpoints

| Order | Current file | First concrete task |
|---|---|---|
| 1 | `core/hdl_process.py` | Split build/simulation/reporting from signature pass logic; reusable test runner |
| 2 | `internal/memory.sv`, `internal/memory.vhd` | Strict memory responder with latency and bounds checks |
| 3 | `internal/soc_main.cpp`, `internal/verification_tb.vhd` | Edge-accurate accepted transaction tracking and test completion |
| 4 | `main.py` | Avoid in-place config mutation; separate `generate` and `validate` stages |
| 5 | `core/make_wrapper.py` | Validate mappings and tie-offs prior to rendering |
| 6 | `core/interface_resolve.py` | Convert to typed interface candidate extraction; remove prompt-dependent correctness |
| 7 | `core/__init__.py`, `core/prompts.py` | Remove in-process Ollama from core path; defer agent prompts to separate harness |
| 8 | `core/bus_defines.py`, `internal/*to_wishbone*` | Audit supported bus adapter semantics and test each independently |
| 9 | `core/order_files.py`, `core/hdl_process.py` | Honor build targets, preprocessing provenance and real compilation order |
| 10 | New `core/schemas.py`, `core/validation/`, `tests/` | Structured data, protocol properties, fixture tests |
| 11 | New optional `mcp_server/` | Expose the stable deterministic APIs as MCP tools |
| 12 | CI/docs/benchmark scripts | Evaluation, reproducibility and release acceptance |

Proposed CLI (not existing commands):

```bash
processorci-wrapper inspect --config path/to/cpu.json --repo path/to/repo
processorci-wrapper generate --config path/to/cpu.json --out candidate/
processorci-wrapper validate --candidate candidate/ --suite qualification
processorci-wrapper report --candidate candidate/ --json
# Agent harness invokes same capabilities through MCP (optional).
```

## 9. Metrics

- **False-pass rate (critical):** signature-passing wrappers subsequently rejected by known good directed/protocol checks.
- **Wrapper qualification success rate:** accepted, fully validated wrapper/core pairs divided by attempted pairs (segmented by protocol and language).
- **Top/port mapping correctness:** semantic correctness against manually audited mappings; separately measure compiler acceptance.
- **Protocol error detection coverage:** fraction of deliberately introduced mapping/handshake faults detected; use mutation fixtures.
- **RV32I subset pass rate:** fraction of applicable directed tests passing, with consistent reference configurations.
- **Attribution accuracy:** portion of failures reliably classified as wrapper/protocol, core, harness/environment, or unknown.
- **Agent repair yield:** initially failing cases corrected without new regressions, per model/harness.
- **Agent efficiency:** validated repairs per tool call/token/cost and wall-clock time.
- **Reproducibility:** repeated runs with pinned inputs produce equivalent wrapper artifacts and test outcomes.
- **Runtime:** median/p95 per generation/validation stage; report compile and simulation separately.

Keep separate baselines for deterministic-only generation, previous one-shot Ollama behavior, and agent-assisted repair.

## 10. First-release milestones and acceptance checklist

### M1 — Behavioral gate without agents (highest value)

- [ ] Existing signature retained as a smoke test only.
- [ ] Reusable validator runs at least T01–T09 for 32-bit Wishbone/unified and split-memory fixtures where applicable.
- [ ] Variable-latency memory and strict transaction monitor enabled.
- [ ] Report includes per-test failure evidence and doesn't treat a target store alone as qualified success.
- [ ] Strict mode does not silently disable assertions or allow unreviewed mandatory signal defaults.
- [ ] At least two known cases that formerly passed signature but fail RV32I tests are reproduced and rejected at an earlier stage.

### M2 — Correct-by-construction generation

- [ ] `InterfaceSpec` and `ConnectionPlan` schemas in place.
- [ ] Port direction/width/role checked before code generation.
- [ ] Unsupported bus protocols and ambiguous reset/tie-offs reported explicitly.
- [ ] Actual memory topology verified by Wrapper; preserves compatible config defaults.
- [ ] Wrapper generation doesn't change canonical config/source files.
- [ ] Known-good fixture wrappers generate and validate reproducibly.

### M3 — Agent-assisted repair (independent harness)

- [ ] Ollama-specific dependencies removed from deterministic generation and CLI defaults.
- [ ] Structured CLI tools and optional MCP server available.
- [ ] Agent fixes a curated set of real mapping/adapter failures using bounded, inspectable patches.
- [ ] Every suggested change is recompiled and rerun against the same required test matrix.
- [ ] Agent cannot modify tests/references or approve its own failures.

### M4 — Suite evaluation

- [ ] Reuse selected RV32I assets from ProcessorCI Tests via stable test manifests.
- [ ] Clearly identify wrapper versus core versus harness failures where evidence allows.
- [ ] Publish pinned success/failure metrics across a representative subset of RV-Bench cores.

## 11. Recommended immediate development sequence

1. **Create fault-reproducing fixtures** from today's signature-pass/RV32I-fail examples. Capture the earliest differing bus transactions.
2. **Harden memory and simulation validation**, including accepted transactions, byte enables, latency and reset; do this *before* deploying an agent so it has a trustworthy pass/fail signal.
3. **Stop silent invalid wiring** and stop modifying production configs before qualification.
4. **Build a typed, deterministic interface specification and adapter mapping**, including proper dual-memory reconciliation.
5. **Introduce an external agent harness + MCP bridge** for ambiguous interfaces and repair, with test feedback and patch limits.
6. **Expand the qualification suite** using ProcessorCI Tests and protocol fault-injection; benchmark gains against the original one-shot method.

**Do not treat the first milestone as “an agent that writes better HDL.”** Treat it as “a validator that distinguishes good wrappers from broken ones,” followed by an agent capable of exploiting that feedback.

## 12. Open design questions for implementation (not blockers to beginning)

- Which existing processor/core fixtures are currently signature-pass/RV32I-fail, and can their exact failure logs be pinned?
- Does the infrastructure require all wrapper bus transactions to obey one Wishbone timing variant, or must it adapt pipelined/classic variants?
- How should the single-memory versus split-memory test harness represent physically distinct ports on shared addressable memory?
- Are 64-bit core data paths an immediate release requirement or a later phase?
- For an agent patch, may it modify only wrappers/mappings/adapters, or is a separately approved upstream RTL patch allowed?
- Which minimum directed suite becomes mandatory for production qualification, and which slower suites remain optional?

## References

- Wrapper repository: https://github.com/LSC-Unicamp/processor_ci_wrapper
- ProcessorCI Tests repository: https://github.com/LSC-Unicamp/processor_ci_tests
- Discover repository: https://github.com/LSC-Unicamp/processor_ci_discover
- MCP Python SDK overview: https://py.sdk.modelcontextprotocol.io/get-started/first-steps/
- MCP specification changelog: https://modelcontextprotocol.io/specification/draft/changelog
# Configuration consolidation alignment (2026-11 audit)

The behavioral gate, nonintrusive wrapper, agent harness, bus adapters and ProcessorCI Tests integration above remain active. Wrapper owns integration evidence, not source discovery or Inspector's descriptive characterization. It consumes the neutral CFG-01 effective job and publishes its own report contract.

| ID / priority | Motivation, owner and groups | Dependencies; input → output | Acceptance and examples | Earlier objective |
|---|---|---|---|---|
| WRAP-01 / P0 | Wrapper disambiguates `two_memory`, `interface`, `connections`, `connections_sv`, clock/reset and diagnostic width. | CFG-01 and DIS-01; resolved source/top/variant → versioned port/bus/binding report and wrapper artifact. | Signature plus behavioral tests; explicit null stays null; inspect `F03x`, `T02x` and `neorv32` conflicts without silently correcting them; single and dual bus cases. | Strengthens Phases 0–2 and the Phase 1 behavioral pass gate. |
| WRAP-02 / P1 | Wrapper separates reusable validation timeout/program/backend policy from intrinsic core integration. | WRAP-01, CFG-01 profiles; effective job + diagnostic profile → reproducible validation command and outcome. | VHDL `neorv32` with library/generic resolution, Verilog/SystemVerilog `ibex`, stage-specific source selection and exactly recorded flags. | Extends Phase 4 parameterization and VHDL support while retaining the nonintrusive wrapper rule. |
| WRAP-03 / P1 | Wrapper exposes stable handoff to NTV, Inspector and Tests. | WRAP-01/02; validated integration report → typed consumer reference. | A wrapper failure is distinct from a core failure; consumer rejects stale source/variant digest; boot/memory assumptions remain explicit. | Implements Phase 5 suite integration; agent-driven Phase 3 can reuse the same deterministic gates. |

The agent harness may propose a binding, but promotion requires the same behavioral evidence and reviewed source/variant digest. Cross-tool dependencies are indexed in `RV-Bench/docs/audits/configuration-consolidation/roadmap-dependencies.md`.

## 13. Reconciled execution plan (2026-11-26)

**Execution checkpoint.** The baseline paragraph below records the state before the first supervised changes; it is retained to explain the gap. Current reviewed commits have removed authored-config mutation during generation, preserved selected legacy RTL order before discovered extras, labeled signature success as smoke-only for SV and VHDL, and pinned synthetic signature-pass/trace-divergence fixtures. The full Python suite passed 46 tests after those commits, including a real Verilator synthetic fixture run; that does not establish clock-edge accepted transactions, delayed ACK behavior or an expected bus oracle. An uncommitted edge/ACK instrumentation change remains under correction because post-edge sampling can misattribute an accepted request. No production `protocol_pass` or `directed_pass` is supported. See `docs/wrapper-coordination.md` for review evidence and serial commit hashes. The CFG-02 native RV-Bench 202-config baseline is pinned separately at `coordination/cfg02-legacy-baseline-v1.json`; Wrapper has not shadow-compared those cases. In F03x and T02x, parameters are omitted, while T02x contains explicit-null connection bindings.

The current `core/hdl_process.py` exposes `validate_wrapper_simulation`, but its success condition is `_parse_signature`: a single write `(0x3c, 0x5)`. `tests/test_hdl_process.py` checks library-name normalization and a missing image, not valid transaction sequences. `main.py` merges files through `set`, then writes `config_data['files']` to the authored JSON before final validation. `core/order_files.py` attempts dependency sorting and therefore can change input order even when no dependency requires it. Existing VHDL templates and GHDL path are present; simulator parity has not been demonstrated. The initial local unit-test run failed during import because `colorlog` and `jinja2` were absent. These are observations, not a claim of a passing or failing HDL fixture.

### WRAP-01 / P0: bounded baseline and behavioral gate

1. Pin a small, model-free fixture manifest with source revision or synthetic origin, exact config, compiler version, memory image, expected transaction list and failure category. Separate known-good integration, known-failing integration, and core/harness failures. Run the existing signature gate on all fixtures first; record where a signature pass hides a fault. A synthetic fixture must be labeled synthetic and cannot count as a real core regression.
2. Preserve the ordered configured RTL list, append discovered dependencies in first-seen order, and only reorder on proven dependency edges. Do not write source discovery back into authored JSON during candidate generation. Check file hashes before/after failure and success. Keep `source_files` separate from RTL closure.
3. At clock edges, monitor accepted and completed requests on each exposed Wishbone port. Check address, write enable, select, write data, response count, order and explicit completion. Run zero and delayed acknowledgments, consecutive requests, split ports and reset interruption. A signature hit remains `smoke_pass` only; `protocol_pass` requires the named matrix and evidence.
4. Emit an immutable, generated integration report with candidate/source digest, commands, simulator version, seed, transaction evidence and per-test status. Until CFG-01 is decided, keep this as a Wrapper-local experimental report and avoid inventing the shared schema. Preserve unknown versus failed versus unsupported.

**Gate:** a pinned signature-pass/bus-fail case fails a named bus invariant, and a pinned known-good case passes it under the same supported profile. Review the HDL and Python diffs, then rerun focused unit and simulator tests before accepting each commit.

### WRAP-01 / P1: typed mapping after contract decision

Extract observed top ports with elaborator evidence, then validate a typed connection plan for role, direction, resolved width, reset polarity, address unit, masks and explicit nulls. Standard mappings should be deterministic; ambiguous mappings remain unresolved. Keep discovered topology distinct from physical memory organization, especially the seven conflicting `two_memory=false` / dual-interface records. Accept no silent constant on an unknown required input. The shared core schema and resolver belong to CFG-01 and are not implemented here.

### WRAP-02 / P1: VHDL and nonintrusive integration

Compare GHDL and Verilator against the same transaction expectations, recording supported timing/width differences. For VHDL, preserve source ordering, library assignments and generics; library settings apply only to VHDL. Keep generated wrappers, traces and reports in a candidate output directory; no source RTL or authored config write. Resolve stage source sets through CFG-01 once provided: `source_sets.files` is ordered RTL, `source_sets.source_files` is authored provenance, excludes preserve order and includes append in order. Until shadow comparison passes, run legacy inputs unchanged.

### WRAP-03 / P1: consumer handoff

Publish a versioned Wrapper integration reference containing source/effective-job digest, observed interface/bindings, explicit nulls, topology uncertainty, validation level and test artifact references. Inspector consumes operational observations without receiving descriptive characterization claims from Wrapper. NTV and Tests select workloads from their own contracts. Consumers reject stale digests; an integration failure must not be relabeled as a core ISA failure without paired evidence.

**Pending cross-tool decisions:** CFG-01 effective-job and report shape; definition of split ports versus storage organization; supported Wishbone timing variant; minimum directed suite and VHDL parity gate. These decisions do not block the bounded fixture, transaction and input-immutability work above.
