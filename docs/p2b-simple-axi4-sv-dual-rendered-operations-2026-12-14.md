# Named simple AXI4 SV Dual rendered operations

Foundation: accepted Wrapper `1427a7b`. The named selected source and
processed-top guards already require exactly 44 Processor endpoints: clock,
reset, 21 primary channel ports and 21 `DATA_AXI_` channel ports. The new
pre-promotion check consumes the generated `Processor` instance and compares
all 42 channel associations with `typed-operation-plan/v1` identity
operations. It records separate primary/data and forward/feedback roles and
rejects a missing, duplicate, aliased, constant, or open selected edge.

The hook runs only for named simple AXI4 SV Dual, after the exact source/map
guard. Unprofiled true, omitted and false compatibility, and the independently
checked SV Single path keep their existing rendering. The focused positive,
primary alias, cross-role alias, data constant and open mutations, hook
selection controls, and directly implicated named Dual pure controls passed:

```text
python -m pytest -q tests/test_p2b_simple_axi4_sv_dual_operations.py tests/test_p2b_simple_axi4_named_dual_complete.py
6 passed
python -m py_compile core/simple_axi4_sv_dual_operations.py core/make_wrapper.py tests/test_p2b_simple_axi4_sv_dual_operations.py
passed
git diff --cached --check
passed
```

This is medium-risk selected mapping admission. No HDL compiler, simulator, or
model ran. The pure plan does not cover the stateful adapter, Wishbone timing,
or electrical behavior. VHDL Dual has a separate port-map representation and
still needs its own rendered-edge admission. P2-B remains Open; frozen
checklist and ledger criteria are unchanged.
