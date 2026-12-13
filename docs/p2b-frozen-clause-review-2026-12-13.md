# P2-B frozen-clause review

Foundation: `9893c4b`. This source-only decision uses the existing three P2-B
clauses and changes no checklist row, criterion or denominator. No simulation
or new test was run. Reviewed source SHA-256 values: `main.py`
`45ccac13b1c9aa84fedade893147d3dfe03c9fa2ec183af516de794fc7ddd917`,
`core/interface_plan.py`
`dd920a77cc31d1832e0fb914bc9031f56f9347ea36e6334953d27d0ce3f157a2`,
`core/checked_sv_instance.py`
`942d093cdafc3d8099c19038ac64159ecbdbbe009eb5033d43247b89c2a441db`,
and `core/make_wrapper.py`
`67009a01af54ca8f6e7e22699e2bf37a18d2bc711dae1e51b6a3eec007a57f81`.

## Declared evidence boundary

The only current **public typed direct** support candidate is
`build_wrapper(typed_sv_direct=...)`: one SHA-pinned, fixed-width, unprepared
SystemVerilog source, classic Wishbone Single, the exact ten 32-bit standard
wrapper signals, and ten identity bindings. The real Verilator observation,
generated-wrapper lint, and one delayed-read/ACK runtime check are accepted
at `7522512`/`9893c4b`. Its explicitly rejected operations, nulls, missing
ports, alternate protocols, VHDL and adapter selections are outside this
candidate; existing legacy commands remain available but are not admitted by
this typed route.

F03x has a separate pinned 40-port typed VHDL overlay/receipt and signature
simulation. T02x has a source-pinned Custom/Dual read-only opt-in with selected
output tie-offs, typed constants, first instruction/data bus events, and a
registered instruction response. Selected SV/VHDL AXI4-Lite public wrappers
have bounded feedback and transaction evidence in the P4-A matrix. Those are
valuable **fixture-specific bindings**. They do not share one general checked
typed plan or a declared P2-B adapter capability profile, and their bounded
simulation does not silently promote unmeasured variants.

| Frozen P2-B clause | Current assessment |
| --- | --- |
| 1. Validate legal names, direction, width, role, duplicate and required/null/default before rendering | Pass for the exact ten-port direct candidate: all ten ports are required, identity-bound, and any null/default is unsupported. Incomplete across the other public routes; T02x uses one reviewed set of explicit null-output choices, while the generic typed contract still cannot represent every required/optional/default state. |
| 2. Deterministic standard mappings and needed typed transformations; actionable ambiguity | Pass for identity only within that direct candidate. `validate_direct_plan` rejects mismatches and duplicate bindings. Reset inversion, constants, slicing/extension, word-address shift and byte-enable transforms are not a common typed operation set; fixed generated expressions elsewhere cannot be counted as such. |
| 3. Supported adapter/template bindings render without guessed RTL | Pass for one generated classic SV direct template through lint and a bounded read/ACK runtime. Pinned F03x/T02x and selected AXI4-Lite paths add specific evidence, but no shared fail-closed declaration covers every publicly selectable adapter/topology/width. |

**Decision: P2-B remains Open.** A synthetic ten-port direct profile alone is
too narrow to close the unchanged standard-interface and adapter criterion,
and the other public selections cannot be relabeled as generally qualified.

## Smallest useful closure implementation

Add an opt-in versioned typed endpoint policy for a *real selected* core:
explicitly bind each observed port, tie off an optional input with a checked
width/type, or mark an optional output intentionally unconnected. Preserve the
v1 identity plan and reject silent null/default inference. The pinned
`picorv32_wb` source is a concrete next target: it has the ten classic
clock/reset/Wishbone ports plus PCPI/IRQ/trap ports and a parameterized header.
The currently pinned source SHA-256 is
`0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622`.
The present checked renderer rejects unbound ports and parameterized headers,
so both are first executable blockers. Resolve only those exact source-pinned
forms, compare the resulting generated wrapper with the accepted PicoRV32
Single binding, then run one independent read/write response fixture. After
that, select a versioned finite adapter capability set and verify each
included SV/VHDL/Single/Dual route against the three clauses; reject the
unselected cases before rendering. This sequence is required before a
defensible P2-B closure decision.
