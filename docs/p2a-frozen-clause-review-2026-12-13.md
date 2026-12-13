# P2-A frozen-clause review

This review uses the three unchanged P2-A criteria in the frozen ledger and
the original Phase 2 roadmap. The declared public typed support candidate is
one source-pinned, 32-bit SystemVerilog Wishbone Single top. Its public route
now requires a fresh Verilator port observation, a separate complete Wishbone
signature, explicit roles, and agreement with the selected Single interface.
The new admission correction requires exactly one observed one-bit input each
for the explicit clock and reset roles. A complete bus with no clock/reset
previously returned `admitted`; the focused pure negative failed before the
correction and passed afterward. It does not infer reset polarity or a clock
domain from the port name.

| Frozen clause | Current evidence and closure limit |
| --- | --- |
| Tool-grounded typed SV/VHDL top, clock/reset, generic/parameter resolution | Selected scalar SV and VHDL observations and bounded parameter/generic cases exist. The public typed route consumes only a one-file fixed-width SV profile; real-core record/hierarchy and general VHDL production selection remain outside it. Clock/reset roles are caller supplied and checked against observed input width, not electrically inferred. |
| Protocol detection separate from mapping, explicit unknown/unsupported | The separate detector has real selected-top Wishbone SV, AXI4-Lite SV and AHB-Lite VHDL port evidence. It reports incomplete, mixed, incompatible and custom shapes without Wishbone fallback. Only the finite Wishbone Single public route consumes its result; other generated routes retain legacy behavior. |
| Actual role topology reconciles `two_memory` without RAM-count inference | The public Single route rejects non-unified bus roles, while the topology receipt keeps physical storage `unknown`. This is a correct finite conflict check, but there is no general split-role correction or verified physical backing for real cores. A false legacy flag is still authoritative outside this selected route. |

**Decision: P2-A remains Open.** The narrow public profile is useful evidence,
but it does not satisfy the original supported-top and actual-topology scope by
itself. The next implementation should connect the source-grounded split role
observer to a selected real-core wrapper route, refuse swapped instruction/data
roles, and establish that route's physical backing separately. Broader
AXI/AHB public selection should consume the detected protocol before mapping.

Risk for this increment: medium admission policy. Validation budget: one
existing focused pure classifier test, Python syntax and diff checks; no new
HDL invocation or simulator run. `python -m pytest -q
tests/test_p2a_observed_protocol.py -k
other_selected_profile_shapes_are_pure_classification_controls` passed
(`1 passed, 3 deselected`) after reproducing the missing-timing-port failure.
The frozen checklist and ledger were not edited.
