# P2-A pinned NEORV32 native record admission

`admit_saved_neorv32_records` turns the accepted GHDL XML excerpt into one
typed, fixture-specific P2-A result. It verifies the excerpt's exact SHA-256,
saved GHDL command/source order, source revision, flat config pin, entity,
clock/reset declarations, and all 20 selected source hashes at admission. It
retains the four original request/response record port directions, types and
member widths. It requires the exact distinct instruction and data
associations and an explicit `Dual` interface selection; swapped, missing or
Single associations fail closed.

The authored legacy `two_memory=false` is reported as a role disagreement.
Explicit `Dual` resolves the **external interface** selection; neither the
excerpt nor this result counts physical RAMs. `physical_storage` remains
`unknown`. The saved excerpt has unknown generic selections and an unresolved
trace type; this adapter admits only the four pinned bus records, and does not
turn the excerpt into a complete NEORV32 observation or claim a fresh GHDL
run. The separately selected 47 generic actuals and executable record bridge
remain governed by `core/neorv32_record_binding.py`.

Risk: high cross-tool metadata. Budget: one focused saved-artifact test with
swapped/missing/Single, artifact-drift and source-root negatives; Python syntax
and diff checks. `python -m pytest -q
tests/test_p2a_neorv32_saved_record_admission.py` passed (1 test). No GHDL or
simulator was run. P2-A remains Open for general record observation, protocol
selection and physical topology. The frozen checklist and ledger are unchanged.
