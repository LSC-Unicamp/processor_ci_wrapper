# Unprofiled AXI4-Lite public route decision

Foundation: Wrapper `8bdfc49`. This source-only review uses `main.py`
SHA-256 `c55f46da5581c02d4060347c50805acad6afc40f254d80b5dbcfe03067f5ebee`
and `core/make_wrapper.py` SHA-256
`ea9b8e7038e83ed7304e53639143d2468b92544fe933034875989d89477cef8d`.
The three unchanged frozen P2-B clauses are in
[the fixed ledger](active-phase0-1-2-4-freeze-ledger.md): pre-render legal
port rules, deterministic typed operations, and checked supported adapter
bindings.

The generated public route reads the selected `interface` or `interface_sv`
in `main.py:527-576`. It accepts authored
`decoupled_write_opt_in=true` for AXI-Lite Single or Dual without an
`axi4lite_capability_profile`; it rejects malformed metadata and a finite
set of contradictory capability claims even on that unprofiled route.
The named Single/Dual source observers run only when the exact
`lite32-serial-okay-cancel-v1` string is present (`main.py:1039-1067`).
An unprofiled true selection still forwards the true adapter switch and
eight feedback bindings (`main.py:1708-1752,1771-1787`) but omits the
named complete endpoint/map flags, typed scalar checks and rendered
adapter receipts (`main.py:1788-1829`). The ordinary staged validator may
run afterward; it does not supply those missing P2-B mapping receipts.
Therefore the route can bypass the named proof for all three frozen
clauses while still producing a selected wrapper.

This is an intentional compatibility entry, not an untested hypothetical.
`tests/test_p2b_axi4lite_vhdl_single_adapter_receipt.py` explicitly
checks that omitted, false and unprofiled true bypass the named adapter
receipt; SV compatibility controls also render unprofiled true. Requiring
the profile for every true selection would change those existing public
commands and is not a backward-compatible guard.

The needed fail-closed selection already exists:
`--require-selected-p2b-binding` (or `require_selected_p2b_binding=True`
for the API) rejects unprofiled true before staging unless an admitted
named AXI4-Lite or simple AXI4 profile is present (`main.py:1101-1106`).
It is generation-only (`main.py:2459-2460`), and
`tests/test_p2b_public_strict_selection.py` has pure negative and named
positive controls. Adding another flag or changing omitted/false/default
behavior would duplicate this policy or break compatibility, so this
review makes no production or test change.

**Concrete next step for P2-B disposition:** use the existing strict flag
in the selected AXI4-Lite closure command and record the exact named
Single/Dual SV/VHDL profiles as the supported finite set. Classify
unprofiled true as compatibility-only, outside that set, with no typed
binding guarantee. If the gate instead requires every publicly selectable
route to satisfy its three clauses, this route is a remaining blocker;
retiring it requires an explicit compatibility migration decision before
making named-profile admission mandatory. This review neither changes the
frozen checklist/ledger nor claims adapter timing qualification.
