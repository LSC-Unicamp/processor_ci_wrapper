# M2 and WRAP-01 finite-route closure — 2026-12-14

**Decision:** M2 and WRAP-01 are closed for the same eight exact selected
public route types certified by [the Phase 2 decision](p2-current-tip-route-closure-2026-12-14.md)
and [the Phase 4 support decision](p4-declared-support-decision-2026-12-14.md).
This applies the [frozen milestone mapping](active-phase0-1-2-4-freeze-ledger.md)
without changing a criterion, gate ID, checklist denominator or command.

The eight routes are PicoRV32 Wishbone Single SV, VexRiscv Wishbone Dual SV
SIMULATION, and AHB-Lite Single, AXI4-Lite Single and simple one-beat AXI4
Single in each of SV and VHDL. Their exact public selections, source and
candidate pins, checked bindings, validated promotions and excluded
capabilities are in the linked Phase 2 decision and its current-pin audit.
P4-A and P4-B close the corresponding selected protocol and external-memory
contracts. The selected evidence includes real PicoRV32 and VexRiscv cores;
the six AHB/AXI Single routes use source-checked synthetic cores and
independent response sinks. A signature smoke alone does not establish a
correct binding or protocol result.

| Frozen milestone | Clause mapping and accepted boundary |
| --- | --- |
| M2 | Its six original bullets map to P2-B (versioned typed plans), P2-A/B (direction, width, role and explicit unsupported/ambiguous mappings), P2-A/P4-B (actual external role topology without assuming physical RAM count), and P2-C (immutable inputs, isolated candidate, reproducible validated promotion). All three P2 gates and the required selected P4-A/B contracts are closed for these eight routes. |
| WRAP-01 | Its frozen map is P1-A/B/C/D plus P2-A/B. The selected protocol monitoring, memory response, directed validation, strict/per-case reports, source observations and generated binding checks are closed at their recorded finite profiles. The original distinction between bus-interface roles and physical memory organization remains explicit; authored nulls are neither silently driven nor treated as typed identity bindings. |

The P1-C T01–T08 workload matrix is the selected PicoRV32 profile; T09 is
the selected NEORV32 split-image fixture. This WRAP-01 decision retains those
exact P1-C boundaries. It does not claim that all eight generated route types
ran the whole directed workload matrix. Their separate P2 and P4 receipts
establish the selected generated binding and bus behavior.

This closure does not certify callable legacy/model paths, unprofiled AXI4-Lite,
named AXI Dual, AHB Dual, full burst AXI4, arbitrary cores or Custom/native
VHDL routes. F03x, T02x and NEORV32 source observations, explicit nulls,
generic and binding conflicts retain their recorded compatibility status.
Their unresolved behavior cannot be borrowed from a certified fixture.
Existing commands remain available under their prior labels.

CFG-02 final-job migration and WRAP-03's shared immutable integration report
and consumer reference are separate gates. Neither is added to M2 or WRAP-01.
The checklist's older unchecked exploratory rows remain historical evidence
and do not expand the frozen acceptance set.

This is an evidence/status review. No production source or HDL fixture changed,
and no simulator rerun is required by the unchanged reviewed receipts.
