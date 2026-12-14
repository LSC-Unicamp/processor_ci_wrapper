# Strict selected VexRiscv Dual binding receipt

Foundation: accepted Wrapper `41a1e28`. The default-off public
`--require-selected-p2b-binding` previously admitted exact named AXI4-Lite
and simple AXI4 bindings but rejected the separately selected VexRiscv
simulation candidate. The exact Vex route already replays its pinned
config, original 27-port Verilator observation, source/checkout/tool,
independent protocol classification, immutable direct plan and corrected
endpoint source. Its renderer checks every Processor association, both
complete endpoint maps, READ_ONLY parameters, typed instruction write-data
zero and reset expression before returning bytes. The public path replays
that receipt before staging and before atomic promotion. These facts meet
the strict flag's **selected deterministic binding** scope.

The strict flag now accepts only the same exact Vex selection, with
`SIMULATION`, `error-free-sink-v1` and both named sink-quiescence inputs.
Non-Boolean strict values, invalid Vex selections and the unselected
legacy Vex route still reject. The existing named AXI selections and
omitted/default route retain their prior code path. One focused pure
public-route test passed, checking the two generated receipts and
known-good preservation on rejections:

```text
python -m pytest -q --tb=short tests/test_p2b_vexriscv_strict_public_selection.py
1 passed in 0.30s
```

Python syntax and staged diff checks passed; no HDL or model ran. This
certifies the exact generated **mapping**, not sink quiescence or executable
protocol behavior. The existing generated-HDL first attempt printed a pass
marker followed by a fatal watchdog and remains unqualified until a clean
separate run. No global P2-B/P4-A closure or change to the frozen checklist
or ledger follows.
