# Public P2-B binding classification

Foundation: accepted Wrapper `d3aee13`. This source-only decision preserves
all existing generation and validation commands. Current `main.py` SHA-256 is
`92bf315ba1fc27187ac4ca9d8d3646e7ad80d8f8abb194d50f4679eafad7ac92`.

| Public selection | Binding classification |
| --- | --- |
| Exact named AXI4-Lite `lite32-serial-okay-cancel-v1` with true `decoupled_write_opt_in`, or named simple AXI4 `simple32-id4-onebeat-okay-v1` with true `accepted_handshake_opt_in`, at admitted SV/VHDL Single/Dual source shapes | `selected_clause_complete` for the finite P2-B binding/render clauses after the selected observer and generated receipts pass. The capability name alone is insufficient. |
| AXI4-Lite `decoupled_write_opt_in=true` with no capability name | `compatibility_unqualified`. The public preflight accepts it, but `axi4lite_named_single` and `axi4lite_named_dual` remain false, so named complete-endpoint, typed rendered-operation and adapter-map receipts do not run. Unsupported authored capability keys are rejected; that does not turn this path into a checked binding. |
| Simple AXI4 `accepted_handshake_opt_in=true` with no capability name | `unsupported`: public preflight rejects before staging. There is no analogous unprofiled *true* simple AXI4 opt-in. |
| Omitted or explicit-false opt-in for either AXI family, and legacy model-generated paths | `compatibility_unqualified`. Their established output bytes and command behavior remain intact, but they cannot inherit named-profile certification. A profile name with false/omitted opt-in is rejected. |

The exact named/compatibility split follows `main.py` preflights and named
flag forwarding near `_preflight_decoupled_write_opt_in`,
`_preflight_accepted_handshake_opt_in` and `build_wrapper`. The accepted
unprofiled AXI4-Lite behavior is documented in
`p2b-axi4lite-unprofiled-capability-boundary-2026-12-13.md`; the required
simple AXI4 name is documented in
`p4a-public-simple-axi4-capability-profile-2026-12-13.md`.

`python main.py --help` lists neither capability metadata field as a CLI
switch, and the generation CLI calls `build_wrapper` without printing a
binding-assurance record. `core/neutral_input.py` returns a neutral
`EffectiveJob` and a projection without selected `interface`/`interface_sv`
or P2-B status; it is not the legacy generation path. The flat compatibility
projection records selected bus/topology defaults and labels non-Wishbone
direct electrical profiles unsupported, but does not certify a named AXI
generated binding. No existing effective-job or validation output should be
interpreted as a P2-B certificate.

**Smallest enforceable optional surface:** a future generation-only
`require_selected_p2b_binding` Boolean, default false, can classify the
selected route after authored preflight and source observation, reject an
unqualified route before rendering, and require a generated receipt before
candidate promotion. When true, it should admit only an exact named profile
whose full source and generated-binding receipts pass, and
reject `compatibility_unqualified` or `unsupported` with a route-specific
reason. A companion structured result should report the exact profile,
source/candidate digests and `selected_clause_complete` status only after
receipts pass. With the flag omitted, keep current bytes and behavior. This
surface is a proposal, not implemented here; it must not infer protocol
timing, electrical behavior or P4-A qualification from P2-B status.

No production source, frozen checklist or ledger changed. No tests, HDL
tools, simulator or model ran; this review used source, docs, CLI help and
effective-job projection inspection only.
