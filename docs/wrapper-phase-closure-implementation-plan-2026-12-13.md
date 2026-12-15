# Wrapper phase closure implementation plan

This plan reads the [Wrapper roadmap](../processorci_wrapper_roadmap.md), the
[frozen active gate ledger](active-phase0-1-2-4-freeze-ledger.md), the
[closure audit](wrapper-frozen-gate-closure-audit-2026-12-12.md), and the
[P4-A decision](p4a-frozen-gate-decision-2026-12-13.md) at foundation
`6a367bc`. It is an implementation order, not a new checklist or a change to
the thirteen frozen P0/P1/P2/P4 criteria. At that plan's 2026-12-13 baseline,
the project checklist and its checked states remained byte-for-byte unchanged;
the later Phase 5 owner decision is recorded below. A fixture pass establishes
only its pinned protocol, width, topology, source and sink schedule. A CPU
signature is smoke evidence, never a substitute for transaction or ISA proof.

## Closure order and evidence rule

1. Establish the supported-profile inventory and three public contracts
   (P0-A/B, P2-A). State unsupported and ambiguous cases explicitly. Keep
   historical captured-only jobs and synthetic fixtures at their actual
   evidence level.
2. Make selected input preparation, rendering, promotion and existing-wrapper
   validation reproducible (P0-C, P2-C). Pin the exact prepared source set,
   consumed inputs, generated validation unit, candidate and final job.
3. Qualify the declared protocol and physical memory profiles independently
   of a CPU instruction result (P1-A/B, P4-A/B), then use those bindings in
   deterministic typed plans (P2-B).
4. Run directed real-core workloads and strict per-test reports (P1-C/D),
   compare final effective SV/VHDL jobs (P4-C), and close M1/M2 and WRAP-01/02
   only when every mapped frozen gate meets its original criterion.
5. Feed accepted report and binding contracts to Phase 5, then qualify
   reproducibility and CI in Phase 6. Phase 3 agent repair and Phase 7 advanced
   capabilities are separately scoped; neither may replace a failed
   deterministic gate.

For each behavioral feature, use one independent master/sink oracle at a
feature checkpoint. Preserve the first failure and its exact source/tool
pins. Apply [testing policy v3](/home/gabcro/Code/Processor_CI/coordination/testing-policy-v3.md):
diff/syntax review for low-risk edits, a small directly implicated check for
selection and command changes, and bounded real HDL only for mapping,
memory or protocol behavior. Avoid a full suite per small edit; run broader
regression at a justified milestone. Do not create new checklist rows.

**Execution checkpoint, 2026-12-13.** The first ordered increments are
integrated through `814c753`: an eleven-case P0-A evidence inventory,
historical P0-B flat-config audit and malformed-authored-interface guard,
P2-A clock/reset and selected SV/VHDL role-map guards with SV source hashes,
opt-in P0-C wrapper/RTL/image validation pins, and a P2-C same-byte symlink
swap rejection before promotion. The focused integrated check passed 64 tests
and 63 subtests. All thirteen frozen active gates remain Open; the checklist
and ledger criteria are unchanged. The next closure work is an executed,
representative P0-A corpus with completed failure classification, accepted
P0-B electrical/shared semantics, and P2-A real role/topology reconciliation;
P0-C/P2-C still need complete effective-input and consumed-include identity.

## Phase 0 — baseline and contracts

### P0-A: pinned representative baseline and real failure classification

**Missing:** the five-case API projection and several real selected jobs are
not yet a reproducible executable corpus across the declared Wishbone, AHB,
AXI/AXI-Lite, memory topology and HDL-language profiles. The two historical
CV32E40S signature-passing defect variants have bounded ACT noncompletion and
response/WB observations, but neither has a completed wrong final state. They
cannot be counted as the two P1-C counterexamples. The frozen P0-A criterion
asks for the first failing operation and bus-trace classification; it does not
require a completed wrong final state.

**Implement:** maintain one machine-readable case manifest with source
revision, flat and neutral config bytes, selected wrapper SHA, tool binaries,
effective argv, program image, seed, sink contract, expected completion and
artifact hashes. Reconstruct a deliberately small representative set in
disposable roots, separating generated, selected-overlay and captured-only
jobs. For each signature-pass/RV32I-fail candidate, run the same image and
reference on a known-good wrapper; capture accepted bus events, retirement or
architectural state and first divergence where the capture supports it. Record
whether the run completes and any terminal result; a timeout must remain a
bounded noncompletion.
Classify wrapper, core, harness or unknown only from this matched evidence.

**Close when:** every declared representative profile has reproducible
revision/config/tool/wrapper/execution evidence, and the frozen real failure
criterion is met with a classified first operation and bus trace. A bounded
noncompletion may satisfy that classification when the evidence isolates the
failure, but cannot be reported as a completed wrong result.

### P0-B: versioned input, plan and report contract

**Missing:** Wrapper-local `InterfaceSpec`, `ConnectionPlan` and
`ValidationReport` v1 codecs exist, but electrical meaning and old-config
defaults are incomplete. Shared consumer approval is a later WRAP-03 handoff,
outside the frozen P0-B acceptance.

**Implement:** publish exact schema/version and compatibility projections for
the three contracts; specify port direction/width, clock/reset polarity,
controller ownership, address units/base, endianness, byte-mask lanes,
completion and explicit null/default meaning per supported profile. Review
the old flat configs against these rules and reject ambiguous values with a
field-level error. Expose the local report projection as an opt-in public
model-free output while keeping legacy JSON and exit codes stable; seek shared
consumer approval before making it the default or calling the schema shared.

**Close when:** all three named contracts are versioned with Wrapper-local
compatibility and electrical semantics, and old configs load with documented
explicit defaults. Unsupported or ambiguous profiles may load into a
fail-closed report; loading them does not validate their electrical behavior.
A pure codec by itself does not close P0-B.

### P0-C: safe, deterministic generation and model-free validation

**Missing:** public `--validate`, staged wrapper promotion, input hashes and
selected source isolation work for bounded jobs. Supported prepared paths
still lack one complete immutable effective-input proof and broad known-good
repeatability; same-user writable paths and final check-to-replace windows
must be bounded or documented under an approved threat model.

**Implement:** make each supported generation profile resolve a prepared
source manifest before validation, run patch/script work only in an isolated
copy, seal the candidate bytes, and bind validation to the same wrapper and
RTL digests used at promotion. Fail before replacement on missing, changed or
unresolved selected inputs. Repeat representative SV and VHDL model-free jobs
with normalized temporary paths and identical pinned results. Keep the
known-good destination byte-identical for staged failure, timeout, compiler
failure and malformed selection.

**Close when:** the original three frozen preservation, model-free execution
and same-input reproducibility criteria hold for the declared supported
generation/validation paths. Signature success remains smoke only.

## Phase 1 / WRAP-01 — behavioral qualification

### P1-A: protocol transaction monitor

**Missing:** the classic edge monitor and selected custom/adapter checks do
not form a complete per-profile accepted/completed, ordering, field,
direction, reset and no-unsolicited-write matrix. F03x remains deliberately
simulation-only; its source-specific timing must not qualify other adapters.

**Implement:** define a monitor contract for each declared core-facing bus.
Capture request acceptance and completion on protocol-correct edges; check
address, data, lane mask, stable wait fields, one response per accepted
request, back-to-back and alternating directions, reset cancellation and
absence of stale write enables. Feed exact ordered events to the existing
transaction oracle. Keep unsupported variants explicit and run each oracle
against an independent sink, not a CPU signature.

**Close when:** the original three P1-A acceptance clauses hold for every
declared supported profile, including 32/64-bit cases where declared.

### P1-B: memory responder and backing topology

**Missing:** synthetic delayed/seeded/strict-address evidence is partial;
the declared 64-bit alignment, conversion, subword and actual split/unified
backing matrix is not complete.

**Implement:** in `internal/memory.sv` and `.vhd`, separate request capture,
delay/seed state, completion and reset cancellation; give CORE and DATA
independent delays and images while allowing verified shared backing. Define
byte address versus backing word index and the chosen 4-byte sliding-window
64-bit policy, then check byte/halfword/word masks, end crossings, overflow,
misalignment and full-word reads/writes. Log compact accepted/completed
events with seed, port and image provenance.

**Close when:** deterministic delays and cancellation, strict invalid-address
behavior, subword/full-word state and verified topology all satisfy P1-B.

### P1-C: directed workloads and qualification decision

**Missing:** synthetic ALU/branch and selected final-state fixtures do not
replace applicable T01–T09 real-core RV32I workloads. Two completed
signature-pass but RV32I-fail wrong-final-state cases are still missing.

**Implement:** build per-test manifests for ALU, dependencies, loads/stores,
branches/jumps, read-after-write, relocation and completion. Use one response
aware runner with each test's image, timeout, expected accepted events and
final memory/register-visible state. Reject missing completion, extra writes,
wrong data or ordering; report the first mismatch. Qualify two distinct
wrapper defects with earlier signature passes, matched known-good references,
first architectural divergence and completed wrong final state.

**Close when:** applicable T01–T09 cases pass on declared 32-bit
unified/split profiles and the two historical-style counterexamples are
rejected by directed evidence. A tohost write alone is insufficient.

### P1-D: strict simulator and per-test reporting

**Missing:** selected strict-token and assertion sentinels exist, but real
case isolation, reviewed define/blackbox/warning policy and response-aware
SV/VHDL parity are incomplete.

**Implement:** make compatibility and strict policies explicit in the
effective job; reject unreviewed assertion disable, blackbox and macro
controls in strict mode. Run each directed case in its own build/image/timeout
context and emit a versioned status with command, source pins, first failure
and trace. Compare equivalent supported SV and VHDL transactions against the
same expected events, preserving differences in tool/library semantics.

**Close when:** strict assertions execute under the reviewed policy, every
case has isolated structured evidence, and supported VHDL/SV behavior agrees
at the accepted-response level. Lint or signature-only parity is not enough.

## Phase 2 — correct-by-construction generation

### P2-A: tool-grounded observed interface and topology

**Missing:** Verilator JSON and GHDL XML observations cover selected tops,
but resolved generic/parameter, clock/reset, non-scalar record, role and
actual backing-topology coverage is incomplete. Unknown protocols must not
fall into Wishbone by default.

**Implement:** normalize selected Verilator/GHDL tool evidence into typed
port/top/hierarchy records with source and tool hashes. Resolve widths,
directions, parameters/generics and role pairs; mark unresolved expressions
and ambiguous clocks/resets explicitly. Keep protocol classification separate
from signal mapping. Compare observed instruction/data roles and backing
memory with authored `two_memory`, treating false as a compatibility default
rather than topology proof.

**Close when:** supported SV/VHDL selections yield typed observations with
the needed resolved values, explicit unknown/unsupported classification, and
real role/topology reconciliation.

### P2-B: checked plans, defaults and adapters

**Missing:** direct typed plans, selected F03x/T02x/NEORV32 bindings and
selected AXI variants remain narrow. General typed transformations, required
versus optional nulls, T02x output semantics and deterministic adapter choice
are unresolved; a generated wrapper can still be electrically wrong.

**Implement:** validate every selected Processor port and wrapper signal
before rendering: legal names, widths, direction, role, duplicate drivers,
required outputs and explicit null/defaults. Implement the roadmap's typed
reset inversion, slice/extension, word-address shift and byte-enable mapping
as reviewed operations, not arbitrary HDL strings. For each supported
adapter/template, bind exact forward and feedback nets, compile the generated
wrapper and run an independent transaction fixture. Resolve T02x clock
enable/read-only outputs and real NEORV32 records from source meaning rather
than choosing a value to satisfy signature smoke.

**Close when:** standard interfaces produce deterministic checked plans,
invalid/ambiguous ports fail before rendering, and every declared supported
adapter binding is electrically and behaviorally qualified.

### P2-C: isolated and reproducible candidate promotion

**Missing:** ordered authored/discovered sources, private copies, explicit
input hashes and a generated preprocessed-unit guard are accepted in bounded
paths. Complete consumed-header closure, generated/missing source identity,
the validator-read-to-promotion link and a representative known-good repeat
matrix are not yet proved.

**Implement:** resolve the actual prepared source set and include graph for
each selected profile, or fail closed when it cannot be established. Bind
regular source and generated processed-unit bytes to validator inputs and
candidate output. Keep private patch/script effects alive through validation,
then seal and rehash the candidate before atomic replacement. Preserve
canonical config/source and known-good output on every failure. Repeat pinned
SV and VHDL known-good jobs with identical selected inputs, normalized argv
and result, without treating intercepted commands as executed jobs.

**Close when:** all three P2-C clauses hold for the declared supported
generation paths; the opt-in in-tree superset does not prove arbitrary
external/generated include closure.

## Phase 4 / WRAP-02 — adapters, machine parameters and effective jobs

### P4-A: supported protocol adapters

**Missing:** the new public simple AXI4 profile declares only a 32-bit,
four-bit-ID, one-beat success-response subset. Selected mask, reset and
arbitration fixtures remain finite schedules. AXI4-Lite channel fairness,
AHB bursts, custom feature limits, other widths/stalls and unsupported
variant rejection are incomplete; default legacy routes are not qualified by
selected opt-in results.

**Implement:** publish one source-backed support matrix per adapter family
with explicit width, role/topology, stall, reset, error and unsupported
feature behavior. For each supported row, run an independent protocol master
and sink through the public generated wrapper: channel acceptance and held
responses for AXI variants, AHB address/data/HREADY phases, Wishbone ACK
timing, masks and alternating/consecutive traffic. Correct adapter RTL and
generated bindings when the first mismatch proves a defect; preserve legacy
default behavior unless deliberately migrated. Reject requested burst/LAST,
error or width behavior absent from an adapter before generation. Do not call
the simple adapter full AXI4.

**Close when:** every declared supported row passes the original protocol
acceptance over its stated widths/topologies/stalls and unsupported/partial
features fail explicitly. A fixture count is not a support matrix.

### P4-B: topology, width and physical machine parameters

**Missing:** split-image and 64-bit lane probes do not establish physical
shared backing, every width conversion, reset/clock, base/endianness and
alignment configuration. The selected 4-byte-aligned 64-bit sliding window
must be a declared profile, not an accidental test assumption.

**Implement:** make the backing arrangement explicit in the typed job;
derive CORE/DATA roles from observed ports and distinguish port count from
memory count. State and enforce byte-address scaling, base, endianness,
32/64-bit lanes, selected sliding-window alignment, unsupported conversion,
reset polarity/clock enable and startup sequencing. Use one shared-memory
and one physically split backing fixture with independent traffic and
read-after-write state checks.

**Close when:** supported configurations preserve correct transactions and
unsupported conversions/topology assumptions fail before simulation.

### P4-C: real effective-job reproduction and VHDL parity

**Missing:** selected F03x/T02x/Ibex/NEORV32 jobs have different levels of
captured or executed evidence. NEORV32 source-library/generic and typed
connection drift is not fully reconciled with the frozen final job; some
historical jobs were intercepted or failed before execution.

**Implement:** materialize a versioned effective-job manifest after source
preparation and mapping: ordered RTL and libraries, wrapper digest, tool
binary/version, flags/macros, generics, memory images, cwd and normalized
argv. Re-run representative frozen and current SV/VHDL prepared jobs when
the frozen path is executable; classify every intentional difference and
preserve unavailable comparisons as unavailable. For VHDL, use reviewed
generics and typed response connections and run positive/negative memory
response traces, not only compilation or a signature.

**Close when:** the three P4-C clauses hold for actual final jobs. Global
CFG-02 equality/publication remains a separate cross-tool decision.

## Downstream phases and milestones

**Phase 3 / M3, separate agent-repair milestone (MCP optional):** after M1's validator and M2's typed
plans are credible, move Ollama-specific prompting out of deterministic
generation; expose stable inspect/plan/render/compile/validate/report tools
through CLI and optionally MCP. Run a single bounded repair agent in a
disposable worktree, forbid test/reference edits and self-approval, and show
reproducible fixes on curated real failures without regressing known-good
cases. Phase 3 is not needed to close the thirteen active gates.

**Phase 5 / WRAP-03:** under the [owner scope decision](p5-wrap03-scope-decision-2026-12-14.md),
reuse already qualified Phase 1 and Phase 4 Wrapper validation receipts
instead of scheduling an additional ISA workload. Identify their exact
profiles, images, expected transactions, completion and timeout, then publish
immutable digest-linked per-test and first-failure evidence. Deliver typed
references to NTV, Inspector and Tests only after shared report-contract
review. Keep wrapper, bus, harness, core and unknown classifications separate.
Inspector owns ISA discovery and ProcessorCI Tests owns later ISA test runs;
neither implementation belongs to Wrapper closure.

The owner later approved the v1 contract and one existing directed capture.
The [finite Phase 5 closure](p5-wrap03-v1-handoff-closure-2026-12-15.md)
records the resulting NEORV32 T09 evidence and typed reference. The original
planning scope above is retained for context.

**Phase 6 / M4:** pin a representative real corpus and a small fault mutation
set, compare known-good and known-bad wrappers under identical profiles,
create CI tiers for pure/schema, protocol simulation, selected core and
on-demand broad benchmark, and publish reproducible metrics and resource
limits. A nightly full suite is not a per-change requirement.

**Phase 7:** advanced multi-core, multi-clock, bursts/cache/reorder,
FPGA hardware and multi-agent planning remain optional until a supported
profile explicitly declares them. Record them as unsupported or deferred;
they do not silently expand the first-release denominator.

**M1** requires P1-A through P1-D, including two qualified broken-wrapper
counterexamples. **M2** requires P2-A through P2-C with P4-A/B contracts for
each selected adapter/topology. **WRAP-01/02** close only when their mapped
frozen gates meet original criteria. **CFG-02** separately requires the
reviewed cross-tool final-job comparison and consumer switch decision.

## First implementation slice from this plan

Expose the existing Wrapper-local `validation-report/v1` projection as an
explicit opt-in on model-free `--validate`. Preserve the default legacy JSON
bytes and exit status; emit exactly one versioned record on success and
ordinary failure when selected, preserving `smoke` versus `directed` versus
`failed` versus `unknown`. Reject the flag on generation. This is a P0-B/P1-D
consumer-evidence increment, not shared schema approval or either gate's
closure. Risk: public compatibility (high). Validation budget: one focused
CLI pass/failure comparison using the existing mocked route, syntax and diff
checks; no HDL or broad suite for this output-only change.

Implemented at `156107d` with default legacy output preserved and opt-in
unknown-proof failure kept nonzero. The next dependency is review of the
three contract meanings and old-config compatibility with the shared
consumers before any default or shared-schema switch. In parallel, P2-C's
consumed-input closure and P4-A/B's declared protocol/topology matrices can
advance without waiting for that switch.
