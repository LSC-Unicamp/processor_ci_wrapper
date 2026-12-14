# Named SV parameter proof at admission

Foundation: `2696450`. The accepted public SV observers already request
`require_resolved_parameters=True` from Verilator. Before this correction,
their five direct `admit_*_observation` functions could also accept a supplied
successful `PortEvidence` whose `resolved_parameters` was `None`. That value
means no parameter proof was requested, while `()` means the selected module
was observed without parameters.

The named AHB Single, AXI4-Lite Single/Dual and simple AXI4 Single/Dual
admissions now reject the missing SV record after the existing protocol and
source checks. A valid empty tuple remains admissible. VHDL admission keeps
its GHDL generic evidence path. The generic Verilator observer and unselected
compatibility routes are unchanged.

Validation: five pure positive/missing-proof pairs, the existing synthetic
AHB control, a VHDL admission control and four stale-source controls passed
(`11 passed`). Syntax and diff checks passed. No Verilator or simulator rerun
was needed for this evidence-boundary correction. This does not establish
general parameter support or close P2-A.
