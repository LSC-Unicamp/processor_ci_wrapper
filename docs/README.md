# Wrapper documentation by role

Wrapper owns generated connection plans, wrapper code, adapter behavior, and
the evidence for validating a selected wrapper. Discover supplies the
complete selected source list. ProcessorCI Tests owns program suites;
Inspector owns descriptive characterization.

| Role | Start here | Placement |
| --- | --- | --- |
| Roadmap and gate status | [Roadmap](../processorci_wrapper_roadmap.md), [frozen progress checklist](project-progress-checklist.md), [frozen gate ledger](active-phase0-1-2-4-freeze-ledger.md) | Keep these established paths stable. The checklist's gate set and denominator are frozen. |
| Current contracts | [Contract index](contracts/README.md), [Wishbone edge profile](contracts/wishbone-edge-profile.md), [directed probe contract](custom-wrapper-probe-contract.md) | Use `docs/contracts/` for contract descriptions and `schema/` for machine-readable schemas. Original pinned paths remain readable. |
| Implementation plans | [Phase closure order](wrapper-phase-closure-implementation-plan-2026-12-13.md), [Phase 2 plan](wrapper-phase2-closure-plan-2026-12-14.md) | Plans explain scope and sequencing; later decisions may supersede their historical status. |
| Accepted decisions | [Phase 2 finite profile decision](p2-frozen-finite-profile-closure-2026-12-14.md), [CFG-02 scoped decision](/home/gabcro/Code/Processor_CI/processor_ci_configuration_contracts/docs/cfg02-discover-wrapper-closure-2026-12-14.md) | Link the decision from affected gates rather than rewriting old evidence. |
| Execution evidence | Gate-prefixed dated Markdown and JSON receipts under `docs/` | Treat saved argv, source hashes, traces, and outcomes as immutable historical records. |
| Coordination history | [Wrapper coordination](wrapper-coordination.md) | Historical handoffs and earlier boundaries, with newer decisions linked nearby. |

The dated evidence files remain at their current paths because tests, plans,
receipts, and source hashes refer to them. New material should use a clear
role and gate name; move an old file only after checking every incoming link
and pinned path. Generated candidates and compiler output belong in isolated
build directories, not in `docs/` or source packages.

## Source and command map

- `main.py` is the public CLI. `run-all.sh` remains the existing batch command.
- [`core/`](../core/README.md) maps production input resolution, interface
  mapping, rendering, validation, and exact selected profiles. Established
  import and source-pinned paths remain readable.
- `templates/` and `internal/` hold generation assets and HDL runtime assets.
- [`scripts/`](../scripts/README.md) documents capture runners. Saved runners are evidence tools, not production
  generation APIs. The [phase-free command migration](script-role-reorganization-2026-12-15.md)
  records the current entry points and the historical receipt boundary.
- `tests/` checks these boundaries; `tests/fixtures/` holds pinned inputs.

For a structural change, first classify whether the path is a public command,
a production import, or a pinned evidence input. Preserve its old behavior and
receipt before changing its location.
