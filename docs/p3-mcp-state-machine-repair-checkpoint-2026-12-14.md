# Phase 3 adapter and template repair checkpoint

The optional workflow CLI and MCP facade now expose `repair-contract`,
`propose-state-machine-patch`, `validate-state-machine-patch`, and
`compare-state-machine-candidates`. These operations extend the private
candidate repair path. Existing generation commands and the frozen checklist
are unchanged.

This bounded path supports the pinned AHB-Lite Single, AXI4-Lite Single, and
simple AXI4 Single fixture profiles. The simple AXI4 SV/VHDL source bodies
are copied byte-for-byte into `core/fixtures/p3_simple_axi4_single_core.*`;
their hashes match the existing fixed-oracle source pins. A proposal must
name a saved failed compile or behavioral
result and return the exact host-supplied behavior contract. The contract
records request and response events, ordering, delayed ACK, backpressure,
arbitration, byte lanes, alignment, error, reset, bounded progress, and both
frontend tool hashes. An altered contract or a different source, job, tool, or
capability is rejected before a run.

Edits are exact, single-occurrence replacements in only the selected
`internal/*_to_wishbone.sv` or `.vhd` adapter and the SV/VHDL wrapper templates.
The host saves their original and proposed hashes and review diffs in an
owner-only state directory. It never writes to the production checkout, core
RTL, tests, references, expected values, assertions, or canonical output.
Staged Jinja templates render in a sandbox with a bounded output size;
ordinary production rendering retains its existing template path.
An unpatched selected template keeps the failed wrapper bytes for the repair
run; patching that template rerenders the selected wrapper in isolation.

Validation replays the failed candidate against its original adapter, runs
the unmodified known-good SV and VHDL fixture controls, then
the proposed SV and VHDL cases. Each existing independent oracle checks its
pinned source, bench, tool, transaction result, and adapter/candidate bytes;
for the proposed cases only, the exact saved adapter and candidate digests
replace their baseline digests. A paired case without changed assets reuses
its identical known-good control. If a patched selected template rerenders
different bytes from a separately altered failed candidate, the result is
`validated_rebased`: passing behavior with repair attribution unresolved.
Results retain each candidate and asset
hash, command/verdict evidence, first failure reason, bounded log tails, and
scratch size. A proposal gets one immutable run attempt. `validated` means
only that this paired fixture matrix passed; it does not qualify an adapter
capability or promote any production file.

The executable AHB case first disabled the selected VHDL request hold and
observed a real behavioral failure. A private VHDL adapter change restored
the held request under that fixture, while an SV template edit exercised
paired rerendering. The failed behavior replayed; both patched cases and both
known-good controls passed.
A separate malformed VHDL adapter proposal was rejected while its unchanged
control passed. The AXI4-Lite fixture separately passed both controls and
both proposed cases with an isolated VHDL template rerender and SV adapter
edit. Its selected template result is `validated_rebased`, since the failed
wrapper bytes were separately altered. Forbidden fixture edits and weakened
behavior contracts fail before execution.

The simple AXI4 Single case disables the VHDL accepted-handshake branch,
reproduces the resulting behavioral failure, and validates a staged adapter
branch correction against the identical failed wrapper bytes. Separate SV
AHB, SV AXI4-Lite, VHDL AXI4-Lite, and SV simple AXI4 cases also reproduce
their disabled selected branches and pass after isolated adapter edits. Each
case checks both language controls and both proposed language results.

This checkpoint covers only the six selected Single fixture route types.
The two supported direct Wishbone real-core repairs are recorded separately
in [the real-core checkpoint](p3-real-core-repair-checkpoint-2026-12-14.md).
Named Dual and custom routes remain outside the approved support set.
Broader reset/error/burst behavior and independent review are still required
before Phase 3 closure or production adapter/template promotion.
