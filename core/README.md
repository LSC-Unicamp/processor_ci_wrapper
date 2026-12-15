# Source layout

`main.py` owns the public CLI. `core/inputs/` loads the selected source set; `core/contracts/` checks typed inputs; `core/observation/` inspects HDL; `core/generation/` renders wrappers; `core/profiles/` holds selected bus and core profiles; `core/validation/` checks compiled and simulated behavior; `core/workflow/` implements the optional stepwise workflow; and `core/reporting/` produces the integration report.

Flat `core.<module>` import paths are compatibility links to their role directories. `core/data/` contains byte-pinned observations required by selected profiles. Some path-sensitive modules stay at the top of `core/`.

See [how Wrapper works](../docs/how-it-works.md) for the runtime flow.
