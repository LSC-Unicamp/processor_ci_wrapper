# Pinned F03x/T02x split-role topology receipt

The selected F03x and T02x VHDL routes now consume an inspectable
`TopologyEvidence` receipt after their exact saved GHDL semantic admission.
F03x's saved `accepted_roles` must match its checked 40-port source map;
T02x's saved `role_groups` must match its pinned instruction/data group. The
shared receipt accepts only those two reviewed profiles and their exact five
instruction and nine data CPU port names.

For the authored `two_memory=false` selection, the receipt reports
`status=observed_split_roles`, `legacy_role_disagreement=true`, and
`physical_storage=unknown`, with distinct sorted port names by role. A missing
or changed legacy flag, swapped role set, or failed semantic admission rejects
selected rendering. The public F03x caller passes its actual config field;
the T02x true-only preflight does the same. Omitted and false routes remain
unchanged. This is external CPU role topology, not proof of two physical RAMs
or electrical protocol behavior. Frozen P2-A stays Open.

Risk: medium selected admission. Three directly implicated pure tests passed;
syntax and diff checks passed. No HDL tool or simulator ran.
