# P2-A typed Single protocol and topology admission

Risk: medium source-only selection policy. Validation budget: extend one existing
pure classifier test with admitted, legacy-conflict and protocol-conflict cases;
syntax and staged diff checks. No HDL tool or simulator run.

The smallest current production selection that could consume P2-A evidence is
the opt-in public `build_wrapper(typed_sv_direct=...)` profile: one pinned
32-bit SV classic Wishbone master, `memory_interface=Single`, and an explicit
typed direct plan. That route currently declares Wishbone from the config; it
does not compare the declaration with the separate port-signature detector or
test an explicit role topology against the legacy memory flag.

`admit_typed_wishbone_single` is a core-only admission helper for that exact
profile. It requires a fresh `unclassified` selected-top tool observation,
detects the complete classic Wishbone master signature, requires every bus pin
to have an explicit `unified` role, checks other assigned roles through the
existing topology validator, and rejects `legacy_two_memory=True` as a role
conflict. AXI4-Lite/AHB-Lite or unknown protocols cannot enter this selected
Wishbone route. The returned physical-storage field remains `unknown`; Single
is a selected interface role, not proof of one physical RAM.

The focused pure check passed: `python -m pytest -q
tests/test_p2a_observed_protocol.py -k
other_selected_profile_shapes_are_pure_classification_controls` (1 passed,
3 deselected). No new HDL evidence is claimed. The helper is not yet called by
the public builder, so it does not by itself close a production selection gap.

Frozen P2-A clauses remain **Open**:

1. Selected scalar SV/VHDL and generic/parameter evidence is bounded; general
   real-core record/hierarchy coverage is incomplete.
2. Finite detected protocol signatures are separate from mapping; the public
   typed route has yet to consume this admission result before rendering.
3. The helper rejects a role/legacy conflict for the finite Single profile,
   but general role topology and physical backing remain unproved.

The next production increment is a narrowly scoped call from the opt-in
`typed_sv_direct` route, using the same pinned source and explicit roles before
its connection-plan validation. The frozen checklist and ledger are unchanged.
