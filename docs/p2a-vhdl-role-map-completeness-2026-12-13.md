# P2-A selected VHDL role-map completeness

Foundation `b3a0552`. `observe_vhdl_top` now rejects a malformed role-map
container or key before GHDL, including two keys that differ only in case.
VHDL identifiers are case insensitive. After GHDL XML identifies the one
original selected entity and its ports, a role key with no original top port
returns `unsupported` with the XML command retained. The existing unknown
result for a missing role and the original-versus-synthesized port comparison
remain in place.

This is explicit selected-top role-map completeness. It does not infer roles,
clock/reset polarity, physical backing storage or a general VHDL record
mapping. P2-A remains Open.

Validation:

```text
python -m pytest -q tests/test_ghdl_port_evidence.py
3 passed, 4 subtests passed
python -m py_compile core/ghdl_port_evidence.py tests/test_ghdl_port_evidence.py
exit 0
git diff --check
exit 0
```

The focused real-tool case compared a generic-resolved exact role map with
a stray key. The stray key stopped after the GHDL XML pass; no synthesized
port or interface was accepted from it.
