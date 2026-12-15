# ProcessorCI Wrapper — Development Roadmap

> **Implementation resumption (2026-12-10):** The user resumed Wrapper work
> under the existing frozen WRAP-01/02/03 and M1–M4 gates. Bounded OpenCode
> assignments use `ic-qwen4/qwen4-35b-a3b`, with at most five Qwen 4 workers
> active at once. The Wrapper supervisor reviews and integrates each result;
> `coordination/phase-scope-policy-v5.md` and `coordination/testing-policy-v3.md`
> still govern scope and validation. Neutral `core-config/v1` version `1.1.0`
> is the intended standard across ProcessorCI tools. Wrapper's flat-config
> production path remains a migration target under CFG-02 and WRAP-02, using
> the shared contract resolver rather than a separate Wrapper core schema.

Project-manager progress tracker: [Wrapper checklist](docs/project-progress-checklist.md). Update its accepted sub-items and evidence as implementation commits land; keep phase and M1–M4 gates open until their full criteria pass.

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
| P0 | `main.py` now leaves the authored config untouched during candidate generation; prior mutation was removed | A full candidate/output promotion boundary is still absent | Keep generated artifacts isolated and verify source/config hashes before promotion |
| P1 | `core/__init__.py` hardcodes a remote Ollama URL; CLI default is `qwen3:14b`, helper defaults use `qwen2.5` | Model/backend choices are coupled to the tool and become stale | Remove direct Ollama calls from the main flow; introduce agent-independent interfaces |
| P1 | `core/interface_resolve.py` parses free-form text/JSON and retries up to 3 times | Repeating prompts is not structured diagnosis/repair | Use typed schemas, static evidence, and bounded agent repair loops |
| P1 | `core/interface_resolve.py` falls back to a Wishbone prompt for other bus types; generator has separate adapter options | Potentially unsupported AXI-Lite/Avalon/Custom mapping can look plausible | Make protocol support explicit; fail or request adapters when unsupported |
| P1 | `main.py` derives `second_memory` from interface classification | Source config `two_memory` defaults are not sufficient to express actual topology | Validate and reconcile observed topology with config; Wrapper owns correction |
| P1 | `main.py` now places selected legacy RTL before discovered extras, and `core/order_files.py` keeps unrelated entries stable | Discovery and dependency detection still need full final-argv equivalence checks | Preserve legacy selection and compare final build inputs before switching consumers |
| P1 | Pre/post-processing uses regex/token heuristics for HDL ports and expressions | Parameterized, packed/structured, mixed HDL ports are brittle | Introduce structured port/interface extraction with parser/elaborator evidence |
| P2 | The Verilog and VHDL verification harnesses are separate | Possible validation semantic drift between languages | Share testcase definitions and expected behavior across backends |
| P2 | Synthetic good/bad fixtures and real Verilator trace regressions are pinned | They demonstrate signature/trace divergence but do not qualify protocol or a real core | Extend directed, response-aware, and real-core fixture coverage |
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

### Phase 5 — Integration report and consumer handoff (P1/P2)

**Finite v1 scope complete:** the owner approved the v1 report contract and
one capture of the existing NEORV32 T09 directed response profile. The
[reviewed report and typed handoff](docs/p5-wrap03-v1-handoff-closure-2026-12-15.md)
retain three earlier smoke reports at their lower level. The selected T09
Custom/native route remains compatibility evidence; this closure does not
add a P2 route or claim ISA discovery.

**Goal:** Publish the Wrapper integration evidence already established by the
qualified Phase 1 and Phase 4 validation workloads, without turning Wrapper
into an ISA discovery or ProcessorCI Tests runner. [The owner scope decision](docs/p5-wrap03-scope-decision-2026-12-14.md)
supersedes the earlier proposed extra RV32I qualification subset.

- [x] Identify the existing qualified validation profile, effective job,
  image, expected transactions, completion rule and timeout in each report.
  Reference a Tests-owned package ID when an existing case has one; do not
  create a second ISA test manifest or require a new ISA-specific run.
- [x] Reuse the accepted directed, protocol and real-core validation evidence
  from earlier phases. Run an existing focused check only if current report
  fields cannot be established from its pinned receipt.
- [x] Preserve configured `march`, when present, as an authored or assumed
  input with its provenance. Do not infer confirmed ISA support, select new
  workloads from an assumption, or treat a Wrapper run as ISA discovery.
- [x] Publish an immutable integration report tied to authored input,
  source, wrapper and effective-job digests, commands, artifacts, transaction
  evidence, validation level and per-test status.
- [x] Separate test outcomes into `wrapper_mapping`, `bus_protocol`, `harness_or_environment`, `core_behavior`, `unknown` where evidence allows; do not infer an unsupported root cause.
- [x] Deliver a typed, stale-digest-rejecting reference to NTV, Inspector and
  Tests. Those consumers choose and execute their own later workloads.
- [x] Preserve test traces and first-failure details to feed automated agent repair.

**Acceptance:** A reviewed immutable report and typed consumer reference
faithfully describe the already qualified Wrapper profiles, preserve unknown
failure attribution, and reject stale source, wrapper or effective-job digests.
The earlier phases retain responsibility for executable wrapper qualification;
Inspector owns ISA support discovery and ProcessorCI Tests owns later test runs.

### Phase 6 — Quality, benchmark and reproducibility (P2)

**Goal:** Make improvements measurable and sustainable across heterogeneous cores.

The owner-approved first-release closure uses two pinned real cores and the
existing eight-route certified protocol fixtures, with executable local tiers;
hosted CI is deferred. The original design inventory below includes broader
mutation examples and future automation and is not a new gate denominator.
The [accepted Phase 6 record](docs/p6-local-qualification-closure-2026-12-15.md)
defines the finite closed scope and its limits.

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
| `directed_pass` | A named Wrapper-directed workload meets its selected transaction and completion contract | Per-test expected events, output and completion checks; no ISA support inference |
| `suite_pass` | Downstream ProcessorCI Tests suite passes outside Wrapper qualification | Tests-owned manifest and report; not a Wrapper Phase 5 gate |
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

### M2 — Correct-by-construction generation (closed for eight exact selected public routes)

The [frozen finite-route decision](docs/m2-wrap01-eight-route-closure-2026-12-14.md)
applies these unchanged bullets only to the eight certified public routes.
Other callable routes retain their separate compatibility or unsupported status.

- [x] `InterfaceSpec` and `ConnectionPlan` schemas in place.
- [x] Port direction/width/role checked before code generation.
- [x] Unsupported bus protocols and ambiguous reset/tie-offs reported explicitly.
- [x] Actual memory topology verified by Wrapper; preserves compatible config defaults.
- [x] Wrapper generation doesn't change canonical config/source files.
- [x] Known-good fixture wrappers generate and validate reproducibly.

### M3 — Agent-assisted repair (independent harness)

- [ ] Ollama-specific dependencies removed from deterministic generation and CLI defaults.
- [ ] Structured CLI tools and optional MCP server available.
- [ ] Agent fixes a curated set of real mapping/adapter failures using bounded, inspectable patches.
- [ ] Every suggested change is recompiled and rerun against the same required test matrix.
- [ ] Agent cannot modify tests/references or approve its own failures.

### M4 — Reproducibility and downstream suite evaluation

- [x] Publish reproducible Wrapper validation metrics from the pinned two-core
  [local qualification](docs/p6-local-qualification-closure-2026-12-15.md) and
  retain the [typed integration reference](docs/p5-wrap03-v1-handoff-closure-2026-12-15.md)
  for later ProcessorCI Tests runs.
- [x] Keep wrapper, core and harness failure labels distinct where evidence
  allows. A mutant NEORV32 runtime timeout remains explicitly unclassified by
  production validation; the separate trusted ACK mismatch is recorded as
  bounded evidence. Tests and Inspector retain their suite and ISA conclusions.
- [x] Compare known-good and known-bad candidates on selected pinned
  PicoRV32 and NEORV32 jobs under identical effective jobs and directed
  profiles; the Custom/native VHDL job is a compatibility qualification, not a
  new P2-certified route.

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
| WRAP-03 / P1 | Wrapper exposes stable handoff to NTV, Inspector and Tests. | WRAP-01/02; validated integration report → typed consumer reference. | A wrapper failure is distinct from a core failure; consumer rejects stale source/variant digest; boot/memory assumptions remain explicit. | Implements Phase 5 report and handoff without another ISA workload; agent-driven Phase 3 can reuse the same deterministic gates. |

The agent harness may propose a binding, but promotion requires the same behavioral evidence and reviewed source/variant digest. Cross-tool dependencies are indexed in `RV-Bench/docs/audits/configuration-consolidation/roadmap-dependencies.md`.

## 13. Reconciled execution plan (2026-11-26)

**Execution checkpoint (after commit `6d571b1`).** Reviewed changes preserve authored config immutability, selected legacy RTL order before discovered extras, and byte-compatible legacy `BUS` records alongside pre-edge ACK-gated `ACCEPTED_EVENT` records. SV and VHDL signature success remains smoke-only. `core/transaction_oracle.py` now compares an explicit ordered expected event list, including port, WE, address, SEL, applicable data, cycle and exact cardinality; `None` is unsupported. Four real Verilator trace fixtures and four legacy regression fixtures passed after the oracle correction, as did 26 focused oracle tests. These are trace-level observations and tests, not response-cardinality proof, explicit testcase completion, a production behavioral gate, or VHDL parity. `core/hdl_process.py` still returns a smoke-only pass when `_parse_signature` sees `(0x3c, 0x5)`; it does not call the new oracle.

**Legacy input checkpoint.** The read-only five-config validation-API capture in `docs/legacy-wrapper-effective-input-baseline.json` freezes ordered inputs and intercepted argv, not final `main.py` commands or executed HDL outcomes. `ibex` distinguishes Wrapper's truthy `files`-first choice from RV-Bench's `sim_files`-first consumer; `neorv32` declares a work library but current `main.py` validation uses `work`; `vexriscv_minimal` lacks generated RTL until preparation; `F03x` and `T02x` omit parameters, while `T02x` has explicit-null connection bindings. The neutral CFG-01 package has a matching Wrapper pre-discovery shadow projection for these five cases. Full source-root/build-dir normalization, final `main.py` argv, VHDL generic/library binding, and executable equivalence remain open. Production remains on legacy inputs. The earlier 46-test checkpoint and post-edge review are historical in `docs/wrapper-coordination.md`.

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

The Phase 5 owner decision reuses prior qualified Wrapper validation receipts.
Wrapper does not schedule a new ISA test subset or discover `march`; later
ProcessorCI Tests and Inspector workflows own those activities.

**Cross-tool decisions:** CFG-01 effective-job field/API contract is approved for shadow comparison; the Wrapper-local synthetic directed result boundary is approved for T4. The owner approved the shared Wrapper integration report/reference v1 for the finite Phase 5 handoff. Pinned-core timing variants, broader directed suites and VHDL parity beyond the selected profiles remain separate qualification scope. The synthetic classic timing profile and interface-count versus storage distinction are settled for T3/T4 only.

## 14. Bounded implementation plan after the oracle gate

The work below retains WRAP-01/02/03 and Phases 0–7 above. Every implementation ticket needs a supervisor source/control-flow design, exact fixture expectations, risk class and bounded validation budget, independent diff review and a serial accepted commit under `coordination/delegation-policy-v2.md` and `coordination/testing-policy-v3.md`. Credible worker evidence may be reused; focused reruns occur when evidence is incomplete or code/integration changes. Full suites and real RTL runs are reserved for justified feature or milestone checkpoints. The CFG-01 decision authorizes pure shadow comparison, not a production schema/resolver switch.

| Ticket | Scope and concrete acceptance | Dependency / boundary |
| --- | --- | --- |
| WRAP-01-T1, accepted `6d571b1` | Pure accepted-event parser/comparator in `core/transaction_oracle.py`; exact ordered plan, first field/cardinality divergence, malformed and absent-plan outcomes. Four real Verilator trace fixtures assert explicit event plans. | Trace evidence only; production validator remains signature-smoke. |
| WRAP-01-T2, accepted | The real `signature_pass_behavior_fail` fixture produces a signature pass and accepted writes at cycles 12 and 14. An explicit one-event plan rejects the second write at index 1 while the validator remains `smoke_only=True`; legacy BUS assertions remain. | Test-only integration evidence; no result promotion or protocol/directed validation. |
| WRAP-01-T3, accepted through `327eadf` | Define and implement a per-port response monitor for a specified Wishbone timing profile. Record request/ACK edges and reset epochs; check stable address/control while stalled, accepted response count, repeated ACK semantics, and no response without request. Cover immediate, delayed, consecutive, split-port and reset cases with real Verilator fixtures. | Main coordinator settled the classic timing and interface-count versus storage distinction on 2026-11-27. `ACCEPTED_EVENT` equality alone is insufficient; this trace/monitor acceptance does not promote production signature validation. |
| WRAP-01-T4, accepted `6328967` | The named synthetic classic workload writes a word, reads back its checked response data, writes the legacy signature and finishes with one reserved tohost completion write. An independent exact ordered accepted-event plan and the T3 response monitor gate promotion; the same-profile extra-write variant keeps its signature but fails the gate. Wrapper-local `directed_validation` distinguishes `unknown`, `unsupported`, `failed` and `passed`. | The coordinator approved this local result boundary after T3. Only the passing named synthetic profile clears `smoke_only`; signature-only and VHDL results remain smoke-only. This does not publish the shared report, qualify a real core or claim general `protocol_pass`/VHDL parity. |
| WRAP-02-T1a, accepted | The read-only command reproduces all five pinned raw input/status projections and the four available normalized validation-API argv lists; VexRiscv remains explicitly unavailable. Normalize both source root and build dir; compare raw field presence, selected RTL, include dirs, flags and intercepted API argv byte-for-byte after normalization. Mark missing prepared sources as unavailable. | Run legacy API only. Do not replace `files`/`sim_files` precedence, `simulation_use_preprocessed`, or authored JSON. |
| WRAP-02-T1b, partial | Mocked `neorv32` captures now pin the final `main.py` call arguments and the three GHDL argv lists through the active validation path: ordered VHDL inputs, Dual-interface choice and effective `--work=work` despite declared `work_library=neorv32`. Capture executable argv after real preparation and mapping, then classify every difference from T1a before accepting CFG-02 Wrapper command equivalence. | Requires T1a and deterministic mapping/preparation; intercepted commands do not establish executable or behavioral parity. |

| WRAP-02-T2 | Inspect final `main.py` and `core/hdl_process.py` VHDL paths against a generic-bearing fixture: compare `generic_map`, effective GHDL `--work`, library tags, frontend flags and exact command order. Add real GHDL runtime parity only after equivalent expected-event instrumentation exists. | Existing five-case API capture does not prove final argv or VHDL behavior. VHDL libraries apply only to VHDL. |
| WRAP-01-T5 / WRAP-03-T1 | After CFG-02 shadow comparisons and coordinator report decision, validate typed port/binding maps against elaborated direction/width/role with explicit nulls, then publish an immutable Wrapper integration report tied to input/source/effective-job digests and artifact references. Test an invalid required input, dual-interface conflict and stale digest. | No new local `core-config/v1` or resolver; generated evidence stays outside the authored core JSON. Inspector remains an independent consumer. |

Under the existing T1b comparison, `bf4b76f` pins a synthetic neutral
simulation-stage exclude/include projection with library pairing and separate
authored provenance. `6d0a917` classifies the saved pinned neorv32 final-job
captures: the same 20 sources/config/revision but an intentional historical
three-command `work` import versus current four-command `neorv32` source and
`work` harness split. These are read-only evidence increments; the authored
generic/connection omissions and stubbed current mapping keep executable
equality and CFG-02 open.

Commit `451ced6` adds an internal immutable `InterfaceSpec`/`ConnectionPlan`
direct-binding preflight with deterministic diagnostics for the supported
synthetic classic Wishbone identity case. It rejects unknown or duplicate
ports, unsupported versions/protocols/operations, mismatched direction,
width or role, and unbound required endpoints without rendering HDL. Real
port extraction, adapters, tie-off rationale, production integration and M2
remain open.

Commit `0704a6a` adds a read-only Verilator JSON elaboration adapter for a
named SV top. It resolves primary input/output logic/bit widths, including a
selected parameter override, into the internal `InterfaceSpec` only when the
caller explicitly supplies classic protocol and every port role. Missing
metadata remains unknown and unsupported datatypes/directions are reported;
production mapping, broader hierarchy/type extraction and M2 remain open.

Commit `7df828b` adds a pure role-evidence topology summary over the internal
typed `InterfaceSpec`: explicit instruction plus data roles remain distinct
regardless of legacy `two_memory`, unified roles are separate, and partial or
mixed evidence stays unknown/unsupported. Physical backing storage is always
unknown in this result. Pinned-core topology verification and M2 remain open.

Commit `739b8dc` checks the assembled Verilator JSON-to-typed-plan path on one
synthetic parameterized SV top: explicit address/ACK bindings pass, while a
width or role mismatch fails at the named binding and a missing role never
produces a plan-ready spec. This is test-only evidence; production generation
and M2 remain open.

Commit `1e8f7b9` adds an opt-in SV generator guard for an explicitly mapped
controller output whose bare processor-port identifier is absent from the
parsed module ports. Strict mapping raises an actionable error at that
fallback; default generation retains its legacy mutation/default behavior.
This does not activate typed mapping in `main.py` or close M2.

Commit `8632650` composes fresh real Verilator JSON top-port evidence, the
internal typed direct-binding preflight and opt-in strict SV instance rendering
for a single-file fixed-width synthetic top. A complete explicit plan renders
without implicit assignments or declarations; width mismatch, unknown core
port and a helper module before the requested top fail closed. Parameterized
headers and unsupported port declarations remain outside this bridge. There
is no `main.py` switch, pinned-core binding, adapter or M2 closure.

Commit `bc45f93` embeds that bridge's actual emitted instance in a minimal
standalone wrapper and passes real Verilator lint/elaboration for ten explicit
synthetic classic bus bindings. Separate pure preflight negatives report a
width mismatch and an unknown required core input. This checks generated SV
syntax only; runtime, pinned cores, production use and M2 remain open.

Commit `02049f7` adds an optional caller-supplied SHA-256 pin for that bridge's
single SV source file. A malformed or stale pin fails before Verilator port
observation; a matching pin renders the same instance as the unpinned path,
and the existing post-observation source-change guard stays in place. This
does not check a canonical config digest, a multi-file RTL closure or an
isolated candidate output, and does not close M2.

Commit `405d8a8` lets the checked bridge observe ordered supporting SV
sources while retaining the selected top file as the sole rendered header.
An instantiated helper resolves in real Verilator JSON, and the emitted
instance lints with both files. Missing helpers, repeated paths and changed
source bytes during observation fail; the top's expected SHA-256 pin remains
top-only. Full RTL closure, helper pins, config digests, candidate promotion,
production use and M2 remain open.

Commit `36761d4` adds optional one-for-one expected SHA-256 pins for the
ordered supporting files. An exact uppercase or lowercase pin preserves the
two-file Verilator observation and lint result; wrong count, malformed and
stale pins fail before observation. These pins cover only the caller-selected
files, not discovery of the full RTL closure or canonical config digests.
Candidate promotion, production use and M2 remain open.

Commit `f1951bc` records a read-only pinned `ibex_top` Verilator JSON
observation against the saved 65-source compile selection. The named top has
separate instruction and data request/grant/response-valid groups with
resolved widths; its native protocol is not a direct classic Wishbone port
group. The legacy `two_memory=true` value does not establish physical backing
storage, which remains unknown. This is one pinned-core topology fact, not a
complete typed plan, adapter, runtime qualification, CFG-02 equivalence or M2
closure.

Commit `0439b62` records the pinned ibex native timing boundary from source:
data requests enter the assertion-only pending tracker on `req && gnt`, while
`rvalid` removes the oldest pending response; payload/error/integrity and
reset handling have separate source constraints. Instruction and data role
groups remain distinct, but latency, same-cycle grant/response, complete
outstanding behavior and physical storage are not proven by this read-only
analysis. Direct classic Wishbone binding remains unsupported pending a
protocol adapter and directed positive/negative timing evidence; M2 stays open.

Commit `3c644fb` classifies pinned F03x VHDL's selected top and overlay as
having separate instruction/data interface roles despite raw
`two_memory=false` and authored `memory_interface="Dual"`. Its saved GHDL
job elaborated and reached only signature smoke; source mappings tie grants
to requests and route external ACK through a selected register path, without
an accepted classic timing proof. Physical backing storage, typed connection
validation and frozen mapped-main equality remain unknown or unavailable;
M2 stays open.

Commit `09a280c` classifies pinned T02x's selected VHDL top and generated
wrapper as dual-role despite raw `two_memory=false`, while preserving three
authored explicit-null instruction outputs. The generated wrapper leaves
those outputs unassigned and binds `clock_en_i` differently from both the
authored literal and unselected overlay; the saved translated GHDL job
elaborates but times out without a signature. No causal failure attribution,
classic timing, physical storage, CFG-02 equality or M2 closure follows.

Commit `6fd0814` classifies the pinned neorv32 selected VHDL CPU as two
separate typed instruction/data request-response record pairs despite raw
`two_memory=false`. Exact source/config/overlay pins and the saved final-job
library drift are recorded. Direct classic Wishbone binding to this CPU is
unsupported; selected generics and typed connections, native response timing,
physical backing storage and executable CFG-02 equality remain open. No
simulator was run for this read-only topology checkpoint, and M2 stays open.

Commit `12ada71` audits the saved real Ibex signature-smoke Wrapper job
against the bounded ProcessorCI RV32I reports. The core revision matches,
but Wrapper and Tests wrapper digests differ and the inspected RV32I runs
pass. No same-tuple signature-pass/RV32I-fail case, first failing operation,
or bus trace is saved. This is P0-A evidence of an original open criterion,
not a new mandatory test or a P0/M1 closure claim.

Commit `581103d` captures the coordinator-selected historical CV32E40S
candidate in disposable builds. The SHA-pinned pre-`cb4378a` wrapper reaches
RV-Bench signature smoke, then the same integration with a pinned ACT I-addi
image times out after an observed data-store request and never writes tohost.
The exact first architecturally differing instruction and response-level trace
are unavailable. This is partial P0-A/P1-C evidence only; neither the Phase 0
failure baseline nor M1's two-case gate is closed.

Commit `d4a05bd` adds one bounded response-edge observation to that same
historical ACT I-addi candidate. At the first store address `0x00008360`,
request/grant/memory ACK are high before the next rising edge, while the
historical core-facing response-valid stays low after it. The first
architectural divergence and a second real case remain open, so P0-A/P1-C
and M1 are still partial.

Commit `a5cdff9` adds an explicitly named synthetic response-driven arithmetic
profile with a six-event accepted/response plan. The positive real Verilator
run clears smoke-only only under its explicit workload ID; the same-ID +1
mutation retains signature and tohost but fails at the computed write. Existing
named profiles pass focused regression, and unnamed arithmetic stays smoke-only.
This is a P1-C/M1 validator increment, not ISA or real-core qualification.

Commit `e5ab4a5` adds an opt-in scalar VHDL top-port observer. GHDL semantic
XML checks original IEEE bit types; GHDL synthesis and Verilator JSON supply
resolved generic-dependent widths with exact name/order/direction agreement.
The synthetic positive and missing-role/inout/generic negatives pass focused
real-tool tests. Native records, production typed binding and M2 remain open.

The M1 responder and SV harness accept an explicit fixed ACK delay
(`a760879`, `bb23992`, `cf30f3d`). Direct memory tests cover masked readback
and cancellation. The synthetic split-port harness test verifies both ports
wait two rising edges and complete once, and the pinned default ibex final
job reproduces its saved signature-smoke evidence. The existing variable
latency profile and M1 acceptance criteria remain open.

The second explicitly named synthetic directed profile at `777c2df` gates a
delayed full-word write, masked overwrite, readback, signature and final tohost
against five exact accepted events and responses. A same-profile extra write
fails despite a passing signature. This is one load/store and read-after-write
increment under the existing M1 workload criterion; ALU, branch/jump,
separate-memory, strict/compatibility controls, VHDL parity and M1 remain open.

Commit `5773e87` adds an opt-in strict Verilator command policy at the
validation API and preserves the default compatibility argv. It removes the
built-in assertion disable, unsupported blackboxing, injected compatibility
defines and warning suppressions; explicit caller flags remain visible, and
VHDL strict requests fail early. This command-construction increment does not
establish strict runtime behavior or close the frozen strictness item.

Commit `3fa7b19` supplies one real Verilator strict runtime check: an opt-in
synthetic assertion fails in strict mode and the same named directed workload
passes under the default compatibility command. Five exact warning classes
observed in the synthetic harness/fixture are waived for this test only. The
broader strictness, caller-flag, per-test reporting and M1 criteria remain open.

Commit `64d6c15` lets an explicit SV split run initialize its data backing
store independently of the core image. A synthetic real Verilator fixture
checks distinct same-address read responses on both ports and exact accepted
signature writes, while the production result remains signature smoke-only.
This advances the frozen separate-memory workload criterion without claiming
real-core correctness, final-state qualification or M1 closure.

Commit `85f92d2` adds a bounded synthetic final-state write/readback fixture
with separate core/data images. The independent test-side oracle matches five
exact selected data-memory events and the response monitor matches six
per-port completions, including the core read. A write-payload mutation keeps
the accepted signature and final tohost writes but fails the original plan at
the first changed `wdata` and returns the wrong readback. Both production
results stay signature smoke-only with no named directed promotion. This
advances the final-state evidence slice without ISA or M1 qualification.

Commit `f684625` adds an explicit named split-final-state profile to the
Wrapper-local directed gate. Each immutable profile now carries selected
accepted-event and complete response plans plus comparison policy. The split
profile requires the extra core read response at cycle 12 as well as five
selected data-memory events: a positive named run passes, a wrong write fails
the selected oracle, and a core-response-only mutation fails the response
plan while the selected oracle passes. Unnamed runs remain signature smoke;
classic and masked-delay results are preserved. This is synthetic-only and
does not close M1 or qualify VHDL or real cores.

Commit `d67c886` adds a synthetic response-driven control-flow fixture. A
returned condition word selects the taken address, and a second returned word
supplies the jump target; the exact five-event plan and response monitor pass
under real Verilator. Inverting the branch decision while retaining accepted
signature and final tohost writes fails the same oracle at the branch address.
This is a non-ISA, test-side branch/jump evidence slice; production remains
smoke-only and the original M1 workload/qualification gates remain open.

Commit `b1bf432` adds a synthetic response-driven arithmetic fixture. Two
accepted reads supply operands to a 32-bit sum; the computed write and
readback, then actual signature and final tohost writes, match six exact
selected-port events and six response completions under real Verilator. A
`+1` mutation preserves signature/tohost but fails the same oracle at the
first changed write data. This is test-side ALU-like evidence without RISC-V
ISA correctness, named production promotion or M1 closure.

**Source and contract rules for every ticket:** one authored operational core JSON; `source_sets.files` is ordered RTL, `source_sets.source_files` is independent authored provenance; stage excludes remove exact entries without reordering and includes append in list order; `include_dirs` is a separate preprocessor path list; VHDL library settings apply only to VHDL; selected build values live in `design.selected_values`, with declarations in shared catalogs. Preserve omission, explicit null and empty values through legacy projection. Classify every shadow mismatch before a consumer migration.
