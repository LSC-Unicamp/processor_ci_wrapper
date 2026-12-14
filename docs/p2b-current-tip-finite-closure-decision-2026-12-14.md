# P2-B current-tip finite-profile decision

Foundation: accepted Wrapper `4ce66ef`, clean isolated worktree. This is an
independent source and accepted-evidence review of the three unchanged frozen
P2-B clauses. No checklist or ledger status is changed here. Current source
SHA-256: `main.py` `92bf315ba1fc27187ac4ca9d8d3646e7ad80d8f8abb194d50f4679eafad7ac92`,
`core/make_wrapper.py` `ea9b8e7038e83ed7304e53639143d2468b92544fe933034875989d89477cef8d`,
and `core/bus_defines.py` `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5`.

| Declared selected profile | Frozen-clause evidence boundary |
| --- | --- |
| PicoRV32 direct SV Wishbone Single | The exact observed 24-port/25-parameter source has explicit endpoint actions and checked direct bindings; the selected generated wrapper has historical lint and delayed-response execution. No other Pico variant is admitted. |
| F03x overlay and T02x read-only selected VHDL Dual | Source-pinned 40-port maps and typed operations check their selected expressions and explicit null/constant/open policy. T02x's authored clock-enable conflict and three outputs have a selected source-grounded disposition; its held bridge has bounded transaction evidence. These policies do not generalize to arbitrary overlays or sinks. |
| NEORV32 selected VHDL Dual | Exact source, 47 typed generic actuals and 13 roles are checked. Eight scalar operations and the native ibus/dbus record bridge have separate admission; saved bridge execution is bounded to that selection. |
| Named AHB Single SV/VHDL | Observed exact Processor ports and rendered receipts cover Processor and 22 adapter associations, parameters, reset and Wishbone edges. The current AHB runtime test source pins were refreshed without rerunning HDL; earlier pinned runtime remains historical evidence. |
| Named AXI4-Lite and simple AXI4 Single/Dual SV/VHDL | Complete selected endpoint/map admission, typed rendered Processor operations, scalar clock/reset and full adapter port/parameter/generic receipts cover the exact declared 32-bit subsets. The final simple AXI4 VHDL Single/Dual adapter receipt is integrated at `e4e6478`; it checks 21 AXI, eight Wishbone and clock/reset edges per adapter. Prior compiler/runtime fixtures remain bounded protocol evidence, not a general AXI qualification. |

**Finite selected-profile decision:** the three frozen P2-B clauses are met
for the exact selections in the table. The last concrete generated-binding
gap named by `p2b-selected-profile-clause-review-2026-12-14.md` was the simple
AXI4 VHDL adapter map; `e4e6478` closes that map gap with post-render checks
before validation/promotion. A finite-profile closure, explicitly scoped as
P2-C's selected-profile closure is, is supportable without changing the three
frozen clauses. P2-A remains a separately open dependency for broader observed
interfaces; the bounded adapter timing and storage questions remain P4-A/B/C.

**Global public-route decision:** a blanket P2-B closure is unsupported.
`main.py` still admits legacy AXI4-Lite
`decoupled_write_opt_in=true` without `axi4lite_capability_profile`
(`_preflight_decoupled_write_opt_in`); the named Single/Dual endpoint and
rendered adapter receipts are enabled only when the exact named capability
is present. This unprofiled true route is explicitly retained as public
compatibility in `p2b-axi4lite-unprofiled-capability-boundary-2026-12-13.md`.
Omitted/false and other historical generated/model routes also retain their
compatibility behavior; they are outside the finite certification and cannot
inherit its typed binding guarantee. The first global closure blocker is an
explicit support classification or equivalent checked binding for this still
selectable unprofiled true route. If the project chooses finite-profile gate
wording, record the exact certified set and compatibility exclusions rather
than calling every public route qualified.

The later phase-closure implementation plan asks for compiler and independent
transaction fixtures for each supported binding. That is a broader release
qualification target than the three frozen P2-B mapping/render clauses; this
review does not reclassify P4-A timing evidence as mapping proof, or claim
fresh HDL execution on the latest pure receipt code. No tests, HDL tools,
simulators or model calls ran for this review.
