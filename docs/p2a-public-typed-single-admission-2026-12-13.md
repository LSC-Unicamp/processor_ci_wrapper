# P2-A public typed Single admission checkpoint

Risk: high public generation admission. Validation budget: one focused real
Verilator selected-top observation, checked render and lint path, plus a pure
role/incomplete-signature conflict control, syntax and diff checks. No bus
simulation or full repository suite.

The opt-in public `build_wrapper(typed_sv_direct=...)` route now observes its
one SHA-pinned SV source in `unclassified` mode before staging. It checks the
returned source pin against the exact selected source, then calls
`admit_typed_wishbone_single` with the caller's explicit roles and the route's
fixed Single selection (`legacy_two_memory=False`). The route rejects an
unknown/incomplete or non-Wishbone protocol and a role/topology conflict before
the checked instance renderer or wrapper staging. The existing renderer still
performs its own fresh typed port and plan validation. Omitted-mode CLI and
other generation routes are unchanged.

The focused public positive passed a real Verilator port observation, checked
render and generated-wrapper lint. Pure public-route controls changed the
selected `cyc_o` role to `instruction` and removed `ack_i` from the observed
signature; each failed before staging and preserved the known-good wrapper.
The test does not claim a simulated Wishbone transaction. The existing
separate runtime fixture supplies only its own bounded behavior evidence.

Validation on this commit:

```text
python -m pytest -q tests/test_p2b_public_typed_sv_direct.py -k 'observes_renders_lints_and_promotes or unclassified_role_or_incomplete_bus'
2 passed, 4 deselected
python -m py_compile main.py tests/test_p2b_public_typed_sv_direct.py
exit 0
git diff --cached --check
exit 0
```

Frozen P2-A remains **Open**. The selected 32-bit scalar Wishbone Single route
now consumes detected protocol and explicit role evidence, but this does not
establish general real-core record/hierarchy/generic coverage, production
AXI4-Lite/AHB-Lite selection, all supported role topologies, or physical
backing. No checklist row, criterion or gate ID was added.
