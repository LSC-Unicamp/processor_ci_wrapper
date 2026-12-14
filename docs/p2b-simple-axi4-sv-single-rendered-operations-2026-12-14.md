# Selected simple AXI4 SV Single rendered operations

Foundation: accepted Wrapper `6e995dc`. The selected source and authored-map
guards already require exactly eleven forward outputs and ten feedback inputs
with resolved names, directions, widths, and one-to-one identity mappings. The
new pre-promotion check consumes the actual generated `Processor` instance and
compares its 21 channel associations against `typed-operation-plan/v1` identity
operations. A missing or duplicate association, alias, constant, or open edge
rejects the selected candidate. The hook runs only for simple AXI4 SV Single;
the omitted compatibility route does not call it.

This is a medium-risk mapping admission change. The focused positive and three
rendered-edge mutations, hook-selection control, and directly implicated
AXI4-Lite operation controls passed:

```text
python -m pytest -q tests/test_p2b_simple_axi4_sv_single_operations.py tests/test_p2b_axi4lite_sv_core_operations.py
4 passed
python -m py_compile core/simple_axi4_sv_single_operations.py core/make_wrapper.py tests/test_p2b_simple_axi4_sv_single_operations.py
passed
git diff --check
passed
```

No HDL compiler, simulator, or model ran. The pure plan does not describe the
stateful adapter, Wishbone timing, or electrical behavior. Selected simple
AXI4 SV Dual, VHDL Single/Dual, and AXI4-Lite Dual have separate rendered
operation boundaries to establish. P2-B remains Open under its frozen clauses;
the checklist and ledger are unchanged.
