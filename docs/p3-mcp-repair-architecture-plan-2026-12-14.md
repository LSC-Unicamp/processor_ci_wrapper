# Phase 3: optional MCP repair architecture and AI work

This plan applies the existing [Phase 3 checklist](project-progress-checklist.md)
without adding gate IDs or changing its closure criteria. It follows
Discover's optional MCP repair architecture
(`processor_ci_discover/docs/mcp.md`)
at the process boundary: ordinary work is deterministic; an external client
may inspect one pinned failure and submit a bounded proposal; the host checks,
executes and records the result. The MCP server is a facade over the same CLI
operations, not an independent implementation or a model runtime.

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
| Normal path | Deterministic discovery without agent startup | Deterministic observation, plan admission, generation and validation; missing required evidence returns an explicit unresolved result |
| Frozen parent | One saved failed report plus clean source revision and input digest | One saved Wrapper failure with effective-job digest, selected source/config/adapter/template hashes, candidate ID and required validation profile |
| Local API | `repair_cli` owns input checks and execution | A Wrapper repair CLI calls existing deterministic APIs and owns all side effects |
| MCP | `repair_mcp` exposes CLI operations over stdio | Optional stdio facade forwards bounded arguments to the Wrapper repair CLI; model chosen by its client |
| Proposal | Shared `repair-proposal/v1` envelope and host-checked action | Reuse shared identity, digest, evidence and gate conventions; add Wrapper typed-plan action only through a versioned shared contract change, with Discover rejecting unsupported actions |
| State | Owner-only private state and separate scratch | Same separation, immutable attempt marker, one saved result per proposal digest, no implicit rerun on `result` |
| Execution | Isolated source copy and bounded frontend gate | Disposable candidate/worktree, fixed compiler and selected behavioral matrix, independently checked known-good controls |

The module layout can mirror Discover's roles under the present Wrapper
package: `core/repair/` for policy and proposal handling,
`core/repair_cli.py` for the process boundary, and `core/repair_mcp.py` for
the optional facade. The existing `main.py` command remains a compatibility
entry point; a `repair` dispatch may forward to the CLI without duplicating
repair logic. MCP requires no agent dependency in ordinary generation.

The first server should expose Discover's seven operation shapes:
`read_failed_report`, `read_candidate`, `read_invocation`, `read_core_file`,
`propose_repair`, `validate_repair`, and `repair_result`. Wrapper-specific
read operations may add bounded interface observation, adapter capability,
and first-mismatch projections. Reads use IDs from the pinned report, never
agent-supplied filesystem roots, shell commands or arbitrary test selections.
Proposal submission records a candidate; validation is a separate host action;
result reads saved evidence. A separate host-controlled promotion command may
publish a validated candidate after review. The model never calls promotion
as an approval shortcut.

## Where AI can add useful hypotheses

| Deterministic result or failure | AI proposal | Required host decision |
| --- | --- | --- |
| Protocol signature is unknown, partial or conflicting | Cite source lines and suggest a bus family, variant and interface role; distinguish AXI4 from AXI4-Lite and native/custom | Reobserve the selected top, check complete direction/width/capability signature, and leave unsupported variants unresolved |
| Several same-width pins could be connected | Suggest core-to-wrapper binding and instruction/data ownership from RTL use and transactions | Admit every name, direction, width, role, driver and complete endpoint set; compile and run role-sensitive traces |
| Reset, clock, address unit or byte-lane semantics are unclear | Suggest a typed invert, constant, address or mask operation with cited evidence | Use the bounded operation vocabulary and compile-time/behavioral checks; reject free-form expressions without a separately reviewed patch path |
| Authored metadata and observed topology disagree | Explain the likely source of the disagreement and propose a revised connection plan | Preserve the authored value and disagreement in the report; independently verify bus roles and backing choice. A Dual label does not prove two physical RAMs |
| A selected adapter cannot satisfy the observed protocol | Suggest a supported capability profile or a small adapter/template patch | Check the exact declared profile; qualify stateful behavior, including waits, masks, reset, responses and protocol limits. Do not claim full AXI4 from a one-beat adapter |
| Compile or behavioral validation fails after a deterministic plan | Read the first compiler diagnostic or first mismatched accepted transaction and propose a minimal mapping or wrapper/adapter patch | Replay the same failed case and all required controls in isolation; compare the new trace with independent expectations and retain the old failure |
| A signature or trace is inconclusive | Suggest the next diagnostic observation, including possible core or harness fault | Preserve `unknown` attribution until evidence separates core, wrapper, memory and harness behavior |

The first repair action should be a **typed connection-plan edit** for an
ambiguous, tool-observed interface. A second action can be a bounded textual
patch to Wrapper-owned generated mapping, adapter or template files when the
typed vocabulary cannot express the fix. Neither action may modify core RTL,
tests, references, expected values, assertions, or a canonical output. A
source patch to a third-party core would be a separate reviewed workflow.

## Proposal and validation contract

Every proposal binds the failed report/candidate, source revision, effective
job digest, selected source/config/adapter/template digests, base candidate
digest, action type, evidence references and explicit unknowns. The host
recomputes those pins before reading source or creating scratch. Inputs and
outputs have versioned JSON schemas, structured error codes and bounded sizes.
`unknown`, `unsupported`, `rejected`, `pending`, `validated` and `qualified`
remain distinct. `validated` records the exact checks run; `qualified` needs
the existing public route's complete required matrix and independent review.

The repair CLI owns a fixed run budget: a bounded number of read calls,
proposals, compiler attempts, simulations, elapsed time, memory and scratch
bytes. It validates allowed patch paths, rejects symlinks and source drift,
and writes the diff, commands, tool versions, test IDs, first mismatch and
artifact hashes into private state. The agent cannot select a weaker suite,
waive a failed assertion or substitute expected values. Candidate promotion
must use the same known-good controls and public route rules as manual work.

## Implementation order and acceptance

1. Freeze a small set of real failed Wrapper reports: one ambiguous bus
   classification, one incorrect same-width connection, and one wrapper or
   adapter defect that deterministic validation already detects. Retain a
   known-good control for each. Label core/harness faults separately.
2. Define the Wrapper report projection and shared proposal extension. Add
   a pure repair CLI for bounded report/source reads and typed-plan admission;
   reuse the existing observation and plan validators. Keep old `main.py`
   generation and validation commands callable.
3. Add isolated candidate rendering, compile and selected behavioral
   validation. Save immutable attempts and results, with no implicit retry.
4. Add the optional stdio MCP facade as a thin CLI client. Exercise each
   operation through CLI first, then verify facade parity. No provider or
   model setting belongs in the server.
5. Move the implicit Ollama fallback out of ordinary generation. Preserve
   the old CLI syntax through an explicit compatibility route while
   model-free generation reports missing metadata or mappings clearly.
6. Run one externally configured repair agent over the curated failures.
   Accept Phase 3 only when its reviewable proposals repair a defined subset,
   the same required validations and known-good controls pass, forbidden
   edits are rejected, and the saved log reproduces every decision. Do not
   infer broader route support or change the frozen checklist denominator.

Small pure schema or error changes need focused checks only when they verify a
real boundary. The final agent demonstration needs actual compile and
behavioral validation because its claim is executable repair.
