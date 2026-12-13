# P2-A selected VHDL source freshness

GHDL `PortEvidence` now appends an optional `source_hashes` field, preserving
existing positional arguments. `observe_vhdl_top` hashes each selected regular
VHDL source before its XML/synthesis observation, rejects a changed path or
bytes before returning success, and carries those pins in the successful
result. The topology adapter rechecks the pins before admitting assigned
roles. Missing or stale pins return `unknown` with no role names or legacy
`two_memory` disagreement.

Risk: medium cross-tool observation admission. The small validation budget was
one focused real GHDL XML/synthesis plus Verilator JSON observation with a
post-observation VHDL source mutation, the directly implicated pure topology
cases, syntax and diff checks. The unchanged source yielded a tool-observed
unified role and an interface-role disagreement with `two_memory=true`. A
missing pin and the changed source each returned `unknown`.

```text
python -m pytest -q tests/test_p2a_tool_observed_topology.py tests/test_interface_topology.py
8 passed, 14 subtests passed
python -m py_compile core/ghdl_port_evidence.py core/interface_topology.py tests/test_p2a_tool_observed_topology.py
exit 0
git diff --check
exit 0
```

This is a point-in-time source check. It does not infer roles or protocol,
prove backing storage, cover record ports, or select production generation.
P2-A remains Open.
