# Wrapper source roles

`main.py` remains the public CLI. Production implementations are being grouped
by responsibility while their established `core.<module>` imports and
source-pinned paths remain callable.

| Role | Current source |
| --- | --- |
| Typed local contracts and flat compatibility projection | `contracts/contract_json.py`, `contracts/interface_plan.py`, `contracts/validation_report.py`, `contracts/flat_compatibility.py` |
| Effective neutral input and source preparation | `inputs/neutral_input.py`, `inputs/order_files.py`, `inputs/preparation_isolation.py`, `inputs/source_tree_integrity.py` |
| HDL observation and binding | Existing flat interface, port-evidence, selected-observation, and typed-binding modules |
| Rendering and generation | `make_wrapper.py`, `defines.py`, `bus_defines.py`; templates remain in `templates/` |
| Build and behavioral validation | `hdl_process.py`, per-test validation, transaction and response monitors |
| Selected profile admission | Existing named core and bus profile modules |

The eight old `core/<module>.py` paths are relative symlinks to their single
source files in `contracts/` or `inputs/`. Their bytes, imports, and pinned
path reads are unchanged. Callers should continue using `core.<module>`;
importing the storage path as a second module name can create two Python
module objects and is not part of this compatibility boundary.

`neutral_validation.py` and other modules that derive paths from `__file__`
remain at their existing locations. Further moves need an explicit path and
evidence review. Model and prompt behavior remains for the separate Phase 3
work; this directory change does not implement that phase.
