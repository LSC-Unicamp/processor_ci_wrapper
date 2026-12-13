# P1-B: conditional final SV Dual port admission

The corrected selected Ibex overlay places the final ANSI
`input logic data_mem_ack` declaration immediately before `` `endif ``. The
old raw-text role checker required a comma or end of the unexpanded module
header after a port name, so `validation_backing=dual_separate` rejected this
legal selected header before build work even though the separate-image public
run had passed through `second_memory=true`.

The role checker now projects only the header's `SIMULATION` and
`ENABLE_SECOND_MEMORY` conditional branches, including a wrapper's selected
pre-module `define`. It checks directions, widths, uniqueness and CORE/DATA
roles in the branch the validator compiles. Unknown, unbalanced or malformed
port conditionals fail closed. A source that declares DATA ports while the
caller chooses `single_shared` remains rejected. This is a finite selected
role-shape check, not a general SV preprocessor or proof of internal CPU
storage. The public corrected overlay remains pinned at SHA-256
`7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627`.

Focused pure checks passed **6 tests**, with three real HDL cases deselected.
The positive selected Ibex `dual_separate` API call reached the mocked build
boundary. Wrong direction, width, name, duplicate port, inactive DATA branch
and unknown conditional mutations each failed before a build directory or
subprocess. The existing plain Dual fixture, historic original-overlay source
check, and test-only corrected-copy source check still passed. Python
compilation and diff checks were clean. No simulator run was needed: the
accepted public two-image run already measured the corrected overlay's real
CORE/DATA responses, while this change only alters pre-build admission.

Historical negative and candidate receipts remain unchanged. P1-B stays Open
for wider selected topology, delay, mask and address behavior; the frozen
checklist and gate criteria are unchanged.
