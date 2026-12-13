# P1-C named synthetic control-flow checkpoint

The existing response-driven control-flow fixture is now an explicitly named
Wrapper-local directed workload, `synthetic_response_branch_jump_tohost_v1`.
Its plan requires a condition read returning bit 0 set at byte address `0x20`,
a taken-path read at `0x40`, a returned jump target read at `0x60`, then one
signature write and one final tohost write. All five accepted events must
match the five response completions in order. No workload is inferred from
HDL flags or trace content.

One focused real Verilator test ran the same synthetic fixture twice in
separate builds. The positive run returned `pass/directed`, five accepted
events, five responses and one final completion. The wrong-branch mutant
kept the signature and tohost writes but returned `directed_failed` at
accepted event index 1, field `addr`; it remained `smoke_only=true`. The
focused command was:

```sh
python3 -m pytest -q tests/test_control_flow_workload.py::ControlFlowWorkloadTest::test_named_response_control_flow_rejects_wrong_branch
```

It passed `1` test in `9.80 s` after a launch check of `20,201,184 KiB`
`MemAvailable` and `14,998,302,720` free bytes in `/tmp`. The selected fixture
SHA-256 was `df19110e30e066913b950a1442891be0bfdbcbcc89addabe5c59a7c4a036d607`.
The directed plan source SHA-256 was
`5d3925d2640da062cc8a0e3c4aa7afcc3b5c080eab52590ae9a0aa36f14d13c6`.
Syntax and diff checks passed. The frozen checklist and ledger were not edited.

This advances the original P1-C branch/jump and signature-only rejection
criteria for one synthetic response profile. It does not prove RISC-V branch
or jump ISA behavior, a real-core final state, relocation, all T01–T09 cases,
or the two completed wrong-final-state historical counterexamples. P1-C and
Phase 1 remain Open.
