# Named simple AXI4 Single complete processed-top endpoints

Foundation: accepted Wrapper `fd6f977`. Before this correction, a public
selected SV or VHDL simple AXI4 Single request could admit the exact original
top, then accept one added non-AXI `extra_i` input in the processed top. The focused public-route negative reproduced this
in both languages: each expected-rejection case failed with `DID NOT RAISE
ValueError` before production edits. The source observation was mocked as
already admitted so the test isolates the later processed/rendered boundary.

The named `simple32-id4-onebeat-okay-v1` Single route now forwards an internal
flag to the SV or VHDL renderer. Before instance rendering it requires exactly
23 Processor endpoints: one scalar clock input, one scalar active-low reset
input, eleven AXI4 forward outputs and ten feedback inputs. It also requires
exactly 21 canonical authored mapping keys. VHDL names are compared without
case sensitivity and clock/reset must have `std_logic` type; SV clock/reset
must have resolved one-bit width. Existing channel guards still enforce each
name, direction, width, identity mapping value and uniqueness. A processed
top that gains `extra_i` now rejects before candidate validation, preserving
the known-good output. The direct unprofiled renderer, omitted/false selection
and Dual routes retain their prior behavior.

Risk was medium pre-render mapping admission. Focused direct positive and
public negative controls, clock-type mutations, the existing Dual complete-set
controls and selected Single operation controls passed:

```text
python -m pytest -q tests/test_p2b_simple_axi4_named_single_complete.py tests/test_p2b_simple_axi4_named_dual_complete.py tests/test_p2b_simple_axi4_sv_single_operations.py tests/test_p2b_simple_axi4_vhdl_single_operations.py
14 passed
python -m py_compile main.py core/make_wrapper.py tests/test_p2b_simple_axi4_named_single_complete.py
passed
git diff --cached --check
passed
```

No HDL compiler, simulator, or model ran. This is processed-top endpoint and
map admission, not simple AXI4 bus behavior or P2-B closure. The frozen
checklist and ledger are unchanged.
