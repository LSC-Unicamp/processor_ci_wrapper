# Phase 3 private candidate repair checkpoint

The Wrapper workflow now exposes `inspect-trace`, `propose-patch`,
`validate-patch`, and `compare-candidates` through its CLI and optional MCP
facade. These operations use the same owner-only state directory and saved
record IDs as inspect, bind, render, compile, and validate. Existing `main.py`
generation and workflow commands are unchanged.

`propose-patch` requires a saved `compile_failed` or `behavior_failed` result.
The proposal contains one to eight exact, single-occurrence UTF-8 replacements
in that result's private wrapper artifact. It records the failed result, base
and proposed digests, and a reviewable unified diff. It cannot name a source
checkout path, change a selected core, adapter, bench, expected result, or
canonical output. Source, config, renderer, adapter, and tool pins are checked
again before execution. Missing, ambiguous, oversized, or stale inputs fail
closed.

`validate-patch` claims one immutable attempt for a proposal. It compiles the
patched artifact and, if compilation succeeds, runs the existing fixed oracle
for the selected source and profile. Each oracle still checks its pinned core,
adapter, bench, tool, program, and expected transaction evidence. Only the
candidate digest is replaced with the proposal's exact saved digest for that
isolated run. A second call reads the saved result without rerunning tools.
The result can be `validated` only after the fixed behavioral oracle passes;
it never promotes a public wrapper or qualifies a route. `compare-candidates`
retains the original failed result and reports the two candidate digests and
the repaired status.

A focused GHDL fixture first compiled a deliberately broken private AHB
candidate and saved `compile_failed`. The repair changed that candidate to a
different digest with a harmless VHDL comment; compilation and the pinned AHB
response oracle then passed. The focused test also checked a missing edit,
trace read, immutable retry, comparison, and CLI readback. Adapter and template
changes use the separate bounded paired-fixture path in
[the state-machine repair checkpoint](p3-mcp-state-machine-repair-checkpoint-2026-12-14.md).
Broader affected-profile and real-core matrices remain required by the Phase 3
architecture plan. This checkpoint changes no frozen checklist item or route
support claim.
