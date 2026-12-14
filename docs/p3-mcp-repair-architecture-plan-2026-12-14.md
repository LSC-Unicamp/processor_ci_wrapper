# Phase 3: MCP workflow and AI-assisted creation and repair

This plan applies the existing [Phase 3 checklist](project-progress-checklist.md)
without adding gate IDs or changing its closure criteria. It follows
Discover's CLI/MCP layering (`processor_ci_discover/docs/mcp.md`): the host owns
deterministic operations and their evidence, while an optional external client
can orchestrate them from the **first** inspection step. MCP is a facade over
the same CLI operations, not an independent implementation or a model runtime.
The normal no-agent path uses those operations directly. An agent may help
classify an ambiguous bus or propose bindings before any wrapper is rendered,
then use the same surface to diagnose and repair a failed candidate.

## Current Wrapper boundary

- The legacy `main.py` generation path uses `core/interface_resolve.py` when
  authored interface metadata or connections are absent. It retries free-form
  model responses up to three times. `core/__init__.py` fixes a remote Ollama
  URL; the CLI defaults `--model` to `qwen3:14b`. The selected typed routes and
  `--validate` have deterministic components, but they do not make this
  fallback model neutral.
- `core/observation/observed_protocol.py` recognizes finite, exact port
  signatures and explicitly returns unknown or ambiguous elsewhere.
  `core/observation/interface_topology.py` separates assigned bus roles from
  physical storage. Neither should guess a connection from a name alone.
- `core/contracts/interface_plan.py` checks exact direct Wishbone identity
  mappings. `core/generation/typed_operation_plan.py` checks a bounded set of
  pure operations. Stateful adapter mappings, record bridges and arbitrary
  HDL expressions need their separate existing admission and validation paths.
- `core/contracts/validation_report.py`, the transaction oracles and the
  per-test runner have typed or structured failure evidence. A signature
  smoke pass alone is not a repair acceptance result.

## Match Discover's architecture

| Layer | Discover pattern | Wrapper Phase 3 counterpart |
| --- | --- | --- |
| Normal path | Deterministic discovery without agent startup | Deterministic inspect, detect, select, bind, render and validate operations; an external agent may orchestrate them from the start, but is never required |
| Frozen parent | One saved failed report plus clean source revision and input digest | One pinned effective job and clean source/config/template digest set; failed reports and candidate IDs join it as work progresses |
| Local API | `repair_cli` owns input checks and execution | A Wrapper workflow CLI calls existing deterministic APIs and owns all side effects |
| MCP | `repair_mcp` exposes CLI operations over stdio | Optional stdio facade forwards workflow CLI operations; model chosen by its client |
| Proposal | Shared `repair-proposal/v1` envelope and host-checked action | Reuse shared identity, digest, evidence and gate conventions; add Wrapper bus, typed-plan and patch actions only through a versioned shared contract change, with Discover rejecting unsupported actions |
| State | Owner-only private state and separate scratch | Same separation, immutable attempt marker, one saved result per proposal digest, no implicit rerun on `result` |
| Execution | Isolated source copy and bounded frontend gate | Disposable candidate/worktree, fixed compiler and selected behavioral matrix, independently checked known-good controls |

The module layout can mirror Discover's roles under the present Wrapper
package: `core/workflow/` for policy and operations,
`core/workflow_cli.py` for the process boundary, and `core/workflow_mcp.py`
for the optional facade. Repair policy belongs in `core/workflow/repair/` and
uses the same candidate and result store. The existing `main.py` command
remains a compatibility entry point; a workflow dispatch may forward to the
CLI without duplicating logic. MCP requires no agent dependency in ordinary
generation.

The public tool surface begins before generation:

| Stage | CLI and MCP operation | Host-owned result |
| --- | --- | --- |
| Inspect | `inspect_project`, `inspect_interface` | Pinned effective job, selected top and tool-observed ports, parameters and source references |
| Detect | `detect_bus`, `propose_bus_profile` | Recognized family/profile or an evidence-backed hypothesis; ambiguous or custom remains explicit until admitted |
| Choose | `list_adapters`, `select_adapter` | Adapter capabilities and a checked choice tied to the admitted bus and requested features |
| Bind | `propose_connections` | Typed connection plan with exact endpoint, operation and role diagnostics |
| Build | `render_wrapper`, `compile_wrapper` | Candidate ID, source digests, build commands and diagnostics |
| Check | `validate_wrapper`, `inspect_trace` | Fixed required test matrix, report and first mismatch |
| Repair | `propose_patch`, `validate_patch`, `compare_candidates` | Isolated plan/HDL patch, diff and rerun evidence |
| Read/publish | `read_candidate`, `read_invocation`, `result`, `export_qualified_wrapper` | Saved bounded records; publication only after host checks and independent review |

These are named CLI operations first and MCP tools second. Reads use IDs from
the pinned job/candidate, never agent-supplied filesystem roots, shell
commands or arbitrary test selections. A `result` read never launches another
job. A model cannot turn `export_qualified_wrapper` into self-approval.

The normal ordered path is `inspect_project → inspect_interface → detect_bus
→ select_adapter → propose_connections → render_wrapper → compile_wrapper
→ validate_wrapper`. `propose_bus_profile` is used only when the deterministic
detector is ambiguous or unknown. A failed candidate then enters
`inspect_trace → propose_patch → validate_patch`; validation loops back through
the same required compile and behavioral checks. An exact recognized bus does
not wait for an agent.

## Where AI can add useful hypotheses from the start

| Workflow point and evidence | AI proposal | Required host decision |
| --- | --- | --- |
| Protocol signature is unknown, partial or conflicting | Cite source lines and suggest a bus family, variant and interface role; distinguish AXI4 from AXI4-Lite and native/custom | Reobserve the selected top, check complete direction/width/capability signature, and leave unsupported variants unresolved |
| Several same-width pins could be connected | Suggest core-to-wrapper binding and instruction/data ownership from RTL use and transactions | Admit every name, direction, width, role, driver and complete endpoint set; compile and run role-sensitive traces |
| Reset, clock, address unit or byte-lane semantics are unclear | Suggest a typed invert, constant, address or mask operation with cited evidence | Use the bounded operation vocabulary and compile-time/behavioral checks; reject free-form expressions without a separately reviewed patch path |
| Authored metadata and observed topology disagree | Explain the likely source of the disagreement and propose a revised connection plan | Preserve the authored value and disagreement in the report; independently verify bus roles and backing choice. A Dual label does not prove two physical RAMs |
| Detected bus has more than one possible adapter or capability profile | Suggest a profile using the observed channels, source semantics and requested features | `select_adapter` compares the complete capability contract before any binding; unsupported features stay unsupported |
| A selected adapter cannot satisfy the observed protocol | Propose a revised state-machine contract and Wrapper-owned adapter implementation, including a larger multi-state change when needed | Requalify the complete advertised profile against an independent protocol oracle and known-good integrations; compilation or one successful transaction is insufficient |
| Compile or behavioral validation fails after a deterministic plan | Read the first compiler diagnostic or first mismatched accepted transaction and propose a minimal mapping or wrapper/adapter patch | Replay the same failed case and all required controls in isolation; compare the new trace with independent expectations and retain the old failure |
| A signature or trace is inconclusive | Suggest the next diagnostic observation, including possible core or harness fault | Preserve `unknown` attribution until evidence separates core, wrapper, memory and harness behavior |

The first agent-assisted creation action should be a **bus/profile hypothesis**
or **typed connection-plan edit** for a tool-observed interface. A repair
action can revise the plan or propose a Wrapper-owned mapping, adapter or
template patch when the typed vocabulary cannot express the fix. Neither
action may modify core RTL, tests, references, expected values, assertions,
or a canonical output. A source patch to a third-party core would be a
separate reviewed workflow.

### Larger adapter state-machine changes

Some incorrect wrappers need a redesigned transaction machine, not a pin
swap. The proposal must therefore name the affected public profile and carry
a **behavioral contract** before presenting HDL: accepted request and
response events; AW/W and AR ordering; held fields through delayed ACK;
backpressure; arbitration and bounded progress; byte lanes and alignment;
error response; reset cancellation and fresh-transaction recovery. The host
compares this contract with the selected adapter's declared capabilities and
rejects an accidental expansion of support.

The agent may submit a substantial, reviewable diff to Wrapper-owned adapter
or template files in a disposable worktree. The host first runs syntax and
structural checks, then independent protocol tests for the affected family,
both SV/VHDL implementations when both are advertised, selected real-core
jobs, and known-good controls. It records the first mismatch and all resource
limits. A failed or partial run keeps the candidate unqualified; the agent
may iterate within a fixed budget. A design that cannot be independently
tested remains a proposal, not an accepted capability.

## Proposal and validation contract

Every proposal binds the initial job snapshot, source revision, effective-job
digest, selected source/config/adapter/template digests, action type, evidence
references and explicit unknowns. A repair also binds the failed report and
base candidate digest. The host recomputes those pins before reading source
or creating scratch. Inputs and
outputs have versioned JSON schemas, structured error codes and bounded sizes.
`unknown`, `unsupported`, `rejected`, `pending`, `validated` and `qualified`
remain distinct. `validated` records the exact checks run; `qualified` needs
the existing public route's complete required matrix and independent review.

The workflow CLI owns a fixed run budget: a bounded number of read calls,
proposals, compiler attempts, simulations, elapsed time, memory and scratch
bytes. It validates allowed patch paths, rejects symlinks and source drift,
and writes the diff, commands, tool versions, test IDs, first mismatch and
artifact hashes into private state. The agent cannot select a weaker suite,
waive a failed assertion or substitute expected values. Candidate promotion
must use the same known-good controls and public route rules as manual work.

## Implementation order and acceptance

1. Define one pinned job snapshot, typed workflow results and structured
   errors. Expose the existing deterministic project/interface observers,
   protocol detector, capability catalog and plan admission through the
   workflow CLI and its thin MCP facade **before** adding an agent. Keep old
   `main.py` generation and validation commands callable.
2. Add `propose_bus_profile` and `select_adapter` with fail-closed capability
   checks, then typed connection-plan submission. Extend shared proposal
   contracts in a versioned way without making Discover accept Wrapper-only
   actions. Verify CLI/MCP parity for initial creation, including unknown and
   conflicting bus evidence.
3. Add isolated candidate rendering, compilation and selected behavioral
   validation through that same surface. Save immutable attempts and results,
   with no implicit retry. No provider or model setting belongs in the server.
4. Freeze curated real cases: ambiguous bus classification, incorrect
   same-width binding, and a known adapter state-machine defect. Retain
   known-good controls and label core/harness faults separately. Demonstrate
   initial creation and failed-candidate repair. Use the state-machine case
   to exercise the larger patch path when its independent oracle is ready;
   this example does not add a frozen closure criterion.
5. Move the implicit Ollama fallback out of ordinary generation. Preserve
   the old CLI syntax through an explicit compatibility route while
   model-free generation reports missing metadata or mappings clearly.
6. Run one externally configured agent across the full inspect-to-validate
   path and the bounded repair loop. Accept Phase 3 only when it produces
   reviewable initial plans and repairs on a defined real subset, the same
   required validations and known-good controls pass, forbidden edits are
   rejected, and the saved log reproduces every decision. Do not infer
   broader route support or change the frozen checklist denominator.

Small pure schema or error changes need focused checks only when they verify a
real boundary. The final agent demonstration needs actual compile and
behavioral validation because its claim is executable repair.
