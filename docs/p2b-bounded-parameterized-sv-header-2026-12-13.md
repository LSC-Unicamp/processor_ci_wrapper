# P2-B bounded parameterized SV header checkpoint

Risk: high cross-tool generated binding. The validation budget was one focused
Verilator observation/lint fixture and directly implicated pure negatives;
there was no simulator build or run. This slice changes only the checked SV
instance renderer and its existing focused test.

The renderer now admits a deliberately narrow first-module header containing
`parameter int` or `parameter integer` declarations with decimal defaults.
Every declared parameter requires one explicit caller-selected positive
integer value at most 4096 and an exact source SHA-256 pin. A port may use
the selected parameter only as `[WIDTH-1:0]`; Verilator must independently
resolve the same selected top name, port names, directions and widths. The
renderer emits an explicit named parameter map and deterministic direct port
associations. Missing selection or pin, unsupported parameter forms and
observed-width disagreement fail closed. Unparameterized no-policy rendering
still follows the existing v1 generator path. `endpoint-policy/v1` remains
available for the separately checked optional-port path.

The source-equivalent synthetic Wishbone fixture selected `ADDR_WIDTH=32`
against an authored default of 16. Verilator observed the 32-bit address,
the generated wrapper used `.ADDR_WIDTH(32)`, and the wrapper lint passed.
Omission of the selection or source pin and selection of width 16 rejected.
The first focused pytest invocation reached passing Verilator lint but failed
on an overly narrow expected diagnostic phrase in the new test; after that
test assertion was corrected, the second focused invocation passed:

```text
python -m pytest -q tests/test_checked_sv_instance.py::CheckedSVInstanceTests::test_bounded_parameter_width_requires_explicit_pin_and_selection tests/test_checked_sv_instance.py::CheckedSVInstanceTests::test_full_direct_plan_renders_only_explicit_connections
2 passed in 0.31s
python -m py_compile core/checked_sv_instance.py tests/test_checked_sv_instance.py
passed
git diff --check
passed
```

The pinned real PicoRV32 Wishbone source SHA-256 is
`0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622`.
It remains unsupported by this bounded parser: `picorv32_wb` is not the first
module in that file, its parameters use packed declarations and nondecimal
literals, and its port block contains comments and conditional declarations.
No real PicoRV32 mapping, parameter choice, or bus behavior is admitted here.
The public typed route still does not accept an endpoint policy or parameter
selection. P2-B remains Open under the frozen criteria.
