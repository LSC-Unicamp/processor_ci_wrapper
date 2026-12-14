# Public strict selected P2-B binding checkpoint

Foundation: accepted Wrapper `a52216a`. The generation-only
`require_selected_p2b_binding` Python option and
`--require-selected-p2b-binding` CLI switch default to false. Old commands
therefore keep their selection and emitted bytes. `--validate` rejects the
switch because it validates an existing wrapper, rather than selecting a
generated binding.

When true, the public path requires an exact named, admitted AXI4-Lite
`lite32-serial-okay-cancel-v1` or simple AXI4
`simple32-id4-onebeat-okay-v1` SV/VHDL Single/Dual selection. The check runs
after the existing source observation and before staging or rendering.
Unprofiled AXI4-Lite true, omitted/false selections, other bus families and
legacy model-generated selections fail with a named-profile diagnostic. A
simple AXI4 true request missing its name already fails in its original
preflight. Typed/overlay routes cannot gain this generated-only selection.

This switch forwards no new renderer mode. The already selected complete
endpoint, typed operation, scalar and adapter-map receipts still run on the
named paths after rendering and before validation/promotion. A failed source
observation or generated receipt remains a failure; the switch cannot turn
metadata alone into an admitted binding. It does not create a new assurance
report or claim adapter timing, complete AXI4 behavior or global P2-B closure.

The focused pure module rejects three compatibility cases before staging,
renders one named AXI4-Lite and one named simple AXI4 SV Single fixture and
observes their existing source/adapter receipt hooks, and checks CLI
generation forwarding plus `--validate` rejection:

```text
python -m pytest -q --tb=short tests/test_p2b_public_strict_selection.py
6 passed
python -m pytest -q --tb=short tests/test_p4a_axi4lite_public_sv_core_optin.py::test_omitted_and_false_match_foundation_bytes
1 passed
```

The first focused collection failed because the fixture imported a
nonexistent `PORTS` alias from an existing test module; changing the import
to its actual `CHANNELS` name fixed only the test. No HDL compiler,
simulator or model ran. Python syntax and staged diff checks passed. Frozen
checklist and ledger files were not edited.
