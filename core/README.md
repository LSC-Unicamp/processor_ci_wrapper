# Wrapper source roles

`main.py` remains the public CLI. Production implementations are being grouped
by responsibility while their established `core.<module>` imports and
source-pinned paths remain callable.

| Role | Current source |
| --- | --- |
| Typed local contracts and flat compatibility projection | `contracts/contract_json.py`, `contracts/interface_plan.py`, `contracts/validation_report.py`, `contracts/flat_compatibility.py` |
| Effective neutral input and source preparation | `inputs/neutral_input.py`, `inputs/order_files.py`, `inputs/preparation_isolation.py`, `inputs/source_tree_integrity.py` |
| HDL observation and binding | `observation/` holds port evidence, topology, protocol observation, and selected interface observations. |
| Rendering and generation | `generation/` holds `make_wrapper.py`, checked instance rendering, typed operations, and template definitions; template assets remain in `templates/`. |
| Build and behavioral validation | `validation/` holds per-test, transaction, directed workload, and response checks. `hdl_process.py` stays at its original location because it derives filesystem paths from `__file__`. |
| Selected profile admission | `profiles/` holds exact named core and bus operations and admission helpers. Location-dependent staged validators stay at their original paths. |

The old `core/<module>.py` paths for relocated modules are relative symlinks
to their single source files in these role directories. Their bytes, imports,
and pinned path reads are unchanged. Callers should continue using `core.<module>`;
importing the storage path as a second module name can create two Python
module objects and is not part of this compatibility boundary.

`neutral_validation.py` and other modules that derive paths from `__file__`
remain at their existing locations. Further moves need an explicit path and
evidence review. Model and prompt behavior remains for the separate Phase 3
work; this directory change does not implement that phase.
