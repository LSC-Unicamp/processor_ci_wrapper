# Selected simple AXI4 VHDL Single rendered operations

Foundation: accepted Wrapper `26b35b7`. The selected source and authored-map
guards already require eleven forward outputs and ten feedback inputs with
resolved names, directions, widths, and unique identity mappings. The new
pre-promotion check consumes the actual generated `Processor` port map and
compares all 21 channel associations with `typed-operation-plan/v1` identity
operations. VHDL port names and identity expressions compare without case
sensitivity. Missing, duplicate, alias, constant, or open selected edges fail
closed. The hook runs only for simple AXI4 VHDL Single; omitted compatibility
does not call it.

Risk was medium for selected mapping admission. A focused positive, three
mutated expressions, a lowercased VHDL port, hook-selection control, and the
directly implicated AXI4-Lite VHDL operation controls passed:

```text
python -m pytest -q tests/test_p2b_simple_axi4_vhdl_single_operations.py tests/test_p2b_axi4lite_vhdl_core_operations.py
4 passed
python -m py_compile core/simple_axi4_vhdl_single_operations.py core/make_wrapper.py tests/test_p2b_simple_axi4_vhdl_single_operations.py
passed
git diff --cached --check
passed
```

No HDL compiler, simulator, or model ran. This pure identity plan does not
describe the stateful adapter, Wishbone timing, or electrical behavior.
Selected simple AXI4 Dual and AXI4-Lite Dual require separate rendered-edge
admission. P2-B remains Open; its frozen checklist and ledger are unchanged.
