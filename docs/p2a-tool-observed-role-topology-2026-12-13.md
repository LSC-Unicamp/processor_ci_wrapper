# P2-A selected tool-observed role topology

`assess_tool_observed_roles` accepts the existing selected-top Verilator JSON or
GHDL XML/synthesis port evidence. It classifies the explicitly assigned roles
only when the successful input observation includes a tool command and selected
source provenance. An unsuccessful observation retains its unknown,
unsupported, or error result. The function does not infer protocol or roles.

The returned `legacy_role_disagreement` flags an assigned split interface with
`two_memory=false`, or an assigned unified interface with `two_memory=true`.
This compares interface-role metadata with the legacy flag. It does not decide
whether the harness has one or two physical backing memories; that field
remains `unknown`.

Risk: medium, because this adds a deterministic observation-to-topology API
without changing generation or existing commands. The validation budget was
one focused real Verilator JSON observation, the existing pure topology test,
syntax, and diff checks. The focused selected SV top resolved four scalar and
32-bit ports, and the explicit role map yielded split roles despite
`two_memory=false`. A failed observation and missing source provenance did not
claim topology. A pure VHDL evidence-shape case checked the second adapter
branch; real GHDL observation behavior is covered separately by
`tests/test_ghdl_port_evidence.py` and was not rerun here.

Validation on this commit:

```text
python -m pytest -q tests/test_p2a_tool_observed_topology.py tests/test_interface_topology.py
8 passed, 14 subtests passed
python -m py_compile core/interface_topology.py tests/test_p2a_tool_observed_topology.py
exit 0
git diff --check
exit 0
```

This is a selected-top adapter. It does not establish physical storage,
generic real-core coverage, VHDL record role binding, protocol timing, or
production selection. P2-A remains Open.
