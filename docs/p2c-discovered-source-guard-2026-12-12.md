# P2-C discovered source promotion guard

The public `build_wrapper` route now receives a snapshot of regular RTL files
in the resolved, ordered validation list from `_build_wrapper`. The snapshot is
taken before `simulate_to_check` and checked immediately before candidate
promotion. A changed or removed captured source raises an error and leaves the
known-good destination intact. This includes discovered files absent from the
authored `files` or `sim_files` selection.

The guard follows the existing validation list and source ordering. It does
not parse a larger dependency graph. Missing paths are excluded from this
snapshot because a preparation or generation step may create them; the
canonical authored-input check still pins selected missing paths. With
`simulation_use_preprocessed`, the generated processed compilation unit is
excluded. The established canonical selected-input, typed input, receipt, and
overlay checks remain in place. Direct `_build_wrapper` callers retain their
signature-compatible behavior through an optional snapshot argument.

The synthetic public-route test covers both outcomes: unchanged discovered
bytes promote the candidate; mutation during mocked validation rejects before
promotion. No HDL tool or model was run for this correction.

P2-C remains open. This finite check does not establish completeness of the
heuristic discovery list, validate include-file dependencies outside that
list, or protect against changes after the final check and before `os.replace`.
