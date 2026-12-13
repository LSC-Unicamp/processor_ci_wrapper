# P2-A selected SV role-map completeness

Foundation `6715941`. `observe_sv_top` already required an explicit role for
each Verilator-observed primary port. It now also rejects role-map keys that
do not name any port on the selected top. Invalid key names and a malformed
role-map container fail before tool invocation. An exact role map still
preserves the observed widths, directions, parameter override and command;
missing roles remain `unknown` with the Verilator command in the evidence.

This is a selected-top mapping check, not role inference. It does not prove
clock/reset polarity, physical storage, record ports, generic Verilator
coverage or protocol behavior. P2-A remains Open.

Validation:

```text
python -m pytest -q tests/test_verilator_port_evidence.py
6 passed, 3 subtests passed
python -m py_compile core/verilator_port_evidence.py tests/test_verilator_port_evidence.py
exit 0
git diff --check
exit 0
```

The focused test ran Verilator on a parameterized top with an exact role map
and a typo-key map; the latter returned `unsupported` with its tool argv.
