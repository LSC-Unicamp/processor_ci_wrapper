# Named AXI4-Lite Single processed endpoint admission

Foundation: Wrapper `fd6f977`. The selected SV and VHDL public route already
observes exactly 21 top ports before processing, and its renderer checks the
19 AXI4-Lite forward and feedback associations. It did not require the later
processed header to retain only those ports. A read-only direct-render probe
at the foundation passed an extra non-AXI `extra_i` input in both languages:
`SV_EXTRA_ACCEPTED True`, `VHDL_EXTRA_ACCEPTED True`. The generic fallback
attached an inferred input value. This is a renderer boundary; it does not
establish that the pinned public processing job changes a source header.

For the existing named `lite32-serial-okay-cancel-v1` Single true selection,
the public route now forwards one internal complete-set flag after selected-top
admission. The renderer requires exactly 21 processed endpoints: 11 forward
outputs, eight feedback inputs, and one-bit `clk_i`/`rst_ni` inputs. It also
requires exactly 19 authored AXI4-Lite mapping keys. It rejects an extra,
missing or duplicate port, a wrong direction or width, a wrong VHDL clock or
reset scalar type, and an extra or missing map key before rendering. Existing
forward/feedback identity and post-render typed-operation checks remain in
place. The flag is never forwarded for unprofiled true, Dual, omitted or false
selections, so those routes retain their existing behavior and bytes.

The focused pure public-route test mocks the earlier exact source observation
and supplies a later processed header with one extra port. Both languages now
reject before the simulator validator and preserve the known-good wrapper.
Direct controls check the exact endpoint/map set, wrong clock width or type,
and the unprofiled compatibility fallback. The directly implicated named Dual
and Single rendered-operation controls also pass. Commands and results:

```text
python -m pytest -q --tb=short tests/test_p2b_axi4lite_named_single_complete.py tests/test_p2b_axi4lite_named_dual_complete.py tests/test_p2b_axi4lite_sv_core_operations.py tests/test_p2b_axi4lite_vhdl_core_operations.py tests/test_p4a_axi4lite_public_sv_core_optin.py::test_omitted_and_false_match_foundation_bytes
15 passed
python -m pytest -q --tb=short tests/test_p4a_axi4lite_public_vhdl_core_optin.py::test_public_vhdl_true_only_adds_the_core_generic
1 passed
```

No HDL compiler, simulator or model ran. This guard covers the processed
endpoint and authored-map completeness of one named Single profile. It does
not classify the adapter's stateful behavior or the general/unprofiled
compatibility route, and it does not add clock/reset associations to the
typed-operation plan. P2-B and parent M2 remain Open under the frozen clauses.
