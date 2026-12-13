# P2-A clock and reset role checkpoint

Foundation: `ec95623`. This bounded correction to `assess_interface_roles`
rejects a declared `clock` or `reset` role unless its port is a one-bit input.
It also rejects a second distinct port assigned either role as ambiguous.
The earlier port-name, direction, width, role, and required-flag checks still
run first. A single valid clock and reset preserve the existing observed bus
role status; partial legacy interface specifications remain permitted.

The result continues to describe assigned interface roles only. It does not
determine clock edge, reset polarity, physical backing storage, or whether
`two_memory=false` represents actual topology. It is not general Verilator or
GHDL observation coverage, and P2-A remains Open.

Validation at this checkpoint:

```text
python -m pytest -q tests/test_interface_topology.py
6 passed, 14 subtests passed
python -m py_compile core/interface_topology.py tests/test_interface_topology.py
exit 0
git diff --check
exit 0
```

No HDL or simulator was run for this typed classification rule. The next
P2-A step is to bind selected tool-observed ports and resolved machine
parameters to these roles, then reconcile observed interface roles with a
separate backing-memory topology record.
