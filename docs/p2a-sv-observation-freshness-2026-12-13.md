# P2-A selected SV source freshness at role admission

The Verilator port observer checks selected source hashes during its own run,
but the later topology adapter previously accepted its saved result after a
source changed. The focused test first produced a valid four-port split role
observation, appended a comment to the selected SV file, and still received
`observed_split_roles` from the old adapter.

The adapter now rehashes each selected regular SV source against the recorded
SHA-256 before returning its role classification. Missing, replaced, changed,
or malformed source pins return `unknown`, with no role names or legacy
`two_memory` disagreement. The unchanged control still classifies split roles.
It reads the existing Verilator evidence and does not invoke another HDL tool.

Risk: medium, as this changes deterministic admission of a prior observation.
The validation budget was the single focused mutation/control test plus the
implicated pure topology cases, syntax, and diff checks. The regression failed
on the old adapter at the stale-source assertion and passed after correction.

```text
python -m pytest -q tests/test_p2a_tool_observed_topology.py tests/test_interface_topology.py
8 passed, 14 subtests passed
python -m py_compile core/interface_topology.py tests/test_p2a_tool_observed_topology.py
exit 0
git diff --check
exit 0
```

This recheck is a point-in-time SV source-pin check. The VHDL evidence type
does not carry source hashes, so its previous status and weaker provenance
remain unchanged. A later source change after this check, physical backing,
general record bindings, and production selection remain outside this slice.
P2-A remains Open.
