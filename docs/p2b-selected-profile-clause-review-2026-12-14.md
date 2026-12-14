# P2-B selected-profile clause review

Foundation: accepted Wrapper `0907596`. This is a read-only assessment of
the three unchanged frozen P2-B clauses. It supersedes the early boundary
in `p2b-frozen-clause-review-2026-12-13.md` for the selected profiles below;
it does not change the checklist, ledger, supported modes, or gate status.

| Frozen clause | Selected-profile evidence at this tip | Decision |
| --- | --- | --- |
| (1) Legal name, direction, width, role, duplicate, and required/null/default rules before rendering | The exact PicoRV32 direct route observes all ports and requires 25 parameter actuals plus 14 explicit endpoint actions. F03x checks 40 pinned associations; selected T02x requires its 40-port source/map, authored present-null outputs, exact source roles and explicit read-only output policy; selected NEORV32 requires 20 pinned sources, 47 typed generic actuals and 13 roles. Named AHB, AXI4-Lite and simple AXI4 Single/Dual routes require their observed selected-top endpoints and complete map keys. | Met for those finite selections. Legacy and unsupported shapes do not inherit it. |
| (2) Deterministic typed mappings and transformations with actionable ambiguity | F03x and T02x consume `typed-operation-plan/v1` for selected constants, inversion, identity, open outputs and F03x address subtraction; NEORV32 checks the scalar operations separately from its pinned native-record bridge. Named AXI routes check complete Processor channels and exact identity/inversion scalar expressions. AHB's exact rendered receipt checks its clock/reset inversion, HLOCK rename and HREADY/HREADYOUT shared net. Mutated, missing, duplicate or ambiguous edges reject on these selected routes. | No remaining concrete generated Processor-map gap found in the declared selections. A common generic operation engine is not required by the frozen wording. |
| (3) Supported adapter/template bindings render without arbitrary guessed RTL | PicoRV32 direct, F03x overlay, T02x held bridge, NEORV32 record bridge, AHB Single and named AXI4-Lite SV/VHDL Single/Dual have source-pinned selected bindings and generated receipts. Named simple AXI4 SV Single/Dual now checks the complete adapter maps at `0907596`. | **Still open:** the selected simple AXI4 VHDL Single/Dual adapter maps lack the corresponding full post-render channel/Wishbone receipt at this tip. A separate worker is preparing it; this review does not count that work until integrated and reviewed. |

The T02x historical `clock_en_i` conflict and three undriven instruction
outputs are resolved only on the explicit selected read-only path:
`clock_en_i`/`fetch_enable_i` render as VHDL `'1'`, and the three outputs
receive source-limited typed tie-offs checked before render. The original
present-null JSON and omitted/false behavior remain distinct. This is not
a general null-output policy. NEORV32's 47 generics and native-record bridge
likewise remain an exact policy, not inferred defaults for other cores.

**Decision:** P2-B cannot close at `0907596` because clause (3) remains
uncovered for selected simple AXI4 VHDL. The smallest P2-B implementation
is the same finite post-render adapter receipt already used for the other
named AXI maps, checking both selected VHDL instances where Dual is chosen,
their full port/generic sets, separate primary/data roles, Wishbone edges,
and clock/reset wiring before validation. If that independently reviewed
slice integrates, no additional generated-binding gap was identified for
this declared selected-profile set. P2-A remains a separate open dependency
and must be assessed on its own frozen clauses; P4-A runtime protocol
behavior and physical storage are not P2-B binding evidence.

No tests, HDL tools, simulators, or model calls were run for this review.
