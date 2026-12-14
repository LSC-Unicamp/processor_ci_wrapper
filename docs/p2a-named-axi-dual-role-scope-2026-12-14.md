# Named AXI Dual P2-A role scope

The later [Phase 2 finite-profile decision](p2-frozen-finite-profile-closure-2026-12-14.md)
classifies both named AXI Dual variants as unsupported for Phase 2
certification. The source and role findings below remain valid; the earlier
statement about public support records the historical state before that
support-scope decision. Existing commands remain compatibility paths.

The current RV-Bench `config/cores` directory contains 202 JSON configs. A
read-only scan of both authored `interface` keys finds **no selected AXI or
AXI4-Lite Dual config**. The existing named AXI4-Lite and simple AXI4 Dual
observers admit exact 40- and 44-port CPU signatures for selected fixtures.
Those fixtures prove distinct primary and data endpoints, with the primary
ports in `other` and `instruction` empty. They do not prove that a primary
read is an instruction fetch. The public selected capability declarations
remain supported; this review does not demote or remove either route.

The strongest real source candidate is Aquila. Its config SHA-256 is
`5cfef5d34d1811590973eb966f33e1f5f099b7c6578d31c13fa822cc2dae959e`,
checkout HEAD is `2e3cdbb2f2e9b794d8eebe3278250f52ecc2acb6`, and original
`aquila_top.v` SHA-256 is
`b16e32aa3528c0f8d26e27ad3b1680ebb4809ad4dc5ddec3de076c4544589fbc`.
The selected 27-file patched `SIMULATION` top has native `M_IMEM`, `M_DMEM`
and device ports, plus 256-bit cache-line data, so its full signature matches
neither named Dual profile. Its separate source association and accepted
native requests do identify IMEM and DMEM origins, but no native-to-AXI
bridge has been implemented or observed. VexRiscv's config SHA-256 is
`0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6`;
its selected `VexRiscv.v` SHA-256 is
`465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f`.
It exposes a Wishbone Dual top, not either named AXI signature. These pins
agree with the earlier real-core survey and native Aquila admission.

`assess_named_axi_dual_role_scope` is an explicit fail-closed decision API.
For either exact admitted named Dual endpoint result it returns
`public_capability_admitted=True` and `p2a_role_certified=False`, with status
`role_unproved`. A mismatched admission or a fabricated instruction label is
`unsupported`. Nothing in this API changes public commands, wrapper bytes,
or their current admission results. It prevents the endpoint observation from
being used as a P2-A role certificate without a distinct role receipt.

## Concrete evidence path

1. Prefer a finite **VexRiscv Wishbone-master to AXI4-Lite-master Dual
   bridge**. Its existing pinned 27-port top admission and independent
   protocol classifier trace `iBusWishbone` to instruction-cache commands
   and `dBusWishbone` to data-memory commands. Both carry 30-bit word
   addresses and 32-bit data; preserve every beat and form byte addresses
   as `{ADR,2'b00}` without truncation. Translate each supported CTI/BTE
   beat into one AXI4-Lite transaction, with independent AW/W acceptance,
   held payload under backpressure, one matched response, and non-OKAY to
   Wishbone ERR. Reject unsupported CTI/BTE, simultaneous ACK/ERR, stale
   responses, missing error/reset policy and unproved protection attributes.
   The existing AXI4-Lite-to-Wishbone adapters run in the opposite direction
   and cannot serve as this bridge. The prior
   `p2a-vexriscv-dual-bridge-contract-2026-12-14.md` supplies its exact
   source-bound endpoint contract. None of its current direct Wishbone
   evidence transfers automatically to an AXI endpoint.
2. Pin the bridged CPU variant's **full** 40-port observed top and exact
   generated association. Trace original iBus request origins to primary
   AR and dBus read/write origins to `DATA_` channels, including direction,
   width, reset, source hashes and parameter values. Reject changed source,
   duplicate ports and ambiguous paths. A separate Aquila native-to-simple
   AXI4 bridge remains possible, but its 256-bit external shape and device
   endpoint require a larger reviewed conversion; do not relabel its native
   ports as AXI.
3. In a separate bounded simulation ticket, record accepted source-attributed
   instruction fetch, data read and data write requests and matching AXI
   handshakes/responses. If both architectural classes can use the primary
   endpoint, report `mixed` with evidence rather than forcing `instruction`.
   Reconcile the proved roles with authored `two_memory` while retaining
   `physical_storage='unknown'`.

No HDL simulation, model call, ledger/checklist edit, support-scope change or
P2-A closure is part of this source-only decision.
