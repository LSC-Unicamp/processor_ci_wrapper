# P2-A decision after selected parameter evidence

Read-only review at Wrapper `5f5a60a` against the three unchanged
[frozen P2-A clauses](active-phase0-1-2-4-freeze-ledger.md). This supersedes
the named SV parameter gap in
[the earlier decision](p2a-current-selected-profile-decision-2026-12-14.md);
it does not alter that ledger or the supported profile declarations.

| Frozen clause | Current finite evidence and decision |
| --- | --- |
| (1) Tool-grounded selected top, types, clock/reset and relevant values | Named SV AHB, AXI4-Lite Single/Dual and simple AXI4 Single/Dual use strict Verilator resolved-parameter records; their direct admission now rejects a missing record. The pinned Pico public direct path compares 25 authored override values plus three source-local constants with Verilator. Named VHDL observations reject generic-name mismatch; pinned F03x/T02x replay saved GHDL semantics, while NEORV32 has its separate 47-value selected-instance GHDL receipt. This is bounded evidence for these exact selected source/profile pairs, not general top or revision coverage. |
| (2) Protocol separate from mapping | The named admission functions classify their exact observed port signatures before renderer mapping and report unsupported for mismatches. Pinned custom/native routes have their own source-bound classification. No Wishbone fallback is part of these selected admissions. |
| (3) Actual role topology and legacy `two_memory` | Single profiles have a unified CPU role and reject an authored split claim. Pinned F03x/T02x and NEORV32 report distinct source-bound instruction/data roles, the `two_memory=false` disagreement and unknown physical storage. Named AXI4-Lite and simple AXI4 Dual admissions prove distinct primary and `DATA_`/`DATA_AXI_` endpoints, but classify primary as `other`, leave `instruction` empty, and set `physical_storage='unknown'`. They compute a Boolean endpoint disagreement from `two_memory` when supplied; that does not resolve whether primary traffic is instruction, data or mixed. |

**Decision: P2-A remains Open.** Clause (3) is the first concrete blocker
across the currently declared selected finite profiles. Named Dual public
routes are selected capability profiles, so silently treating them as
compatibility-only to close a smaller set would change the supported scope.
The accepted [Dual source/traffic review](p2a-dual-primary-traffic-role-boundary-2026-12-14.md)
already shows primary read and write activity but no instruction-fetch
identity; a read alone cannot establish that role. Its fixture configs also
omit `two_memory`, so they do not exercise an authored false conflict. Two
adapter endpoints do not establish two physical RAMs.

The smallest closure-directed evidence is one source-pinned selected Dual CPU
whose instruction-fetch and data-access request origins are distinguishable,
plus exact associations from those origins to primary and `DATA_` or
`DATA_AXI_` ports. If primary carries both classes, a bounded accepted
source-attributed trace must prove that mixed role. Reconcile an authored
`two_memory` Boolean against the proved roles and keep physical storage
unknown. This requires a new selected role receipt; the existing synthetic
Dual adapter fixtures cannot provide architectural origin evidence.

Current source pins include `core/verilator_port_evidence.py`
`7534d810736830b0c7811deb7506b5ec1fe1c920aeb8fdab4b5d3b9fb05f49ec`,
`core/checked_sv_instance.py`
`e9b3c091fb0960887eb8431709e361b2489b22cc356eefff3b080db5c56c34ea`,
`core/axi4lite_dual_selected_observation.py`
`7f68da9befcb58fb177f847be4c430484380a1149bc8c6cb7cccedc058ce4c9c`,
and `core/simple_axi4_dual_selected_observation.py`
`ac2989eb996ba5a63138df87d0a3cf278fa9eaab9871ae29c4476b4e5dba12fc`.
No new test, HDL run or production change was made.
