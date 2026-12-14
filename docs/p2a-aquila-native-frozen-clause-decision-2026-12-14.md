# Aquila native P2-A frozen-clause decision

Foundation: accepted Wrapper `a13605d`, clean isolated worktree. This is a
read-only assessment of the three unchanged frozen P2-A clauses for the
exact 27-source, patched `SIMULATION` Aquila top, not a named AXI Dual
profile. Current source SHA-256 values are
`core/aquila_source_association.py`
`fbf5a1e7d1e85c1bc06113881f05a345ceb3ab205abfda29123b480e74ff464e`
and `core/aquila_native_top_admission.py`
`a38613173f867823222f97c3166c8381dcc5478c75b93d5fc76b054b40435e5c`;
the committed JSON observation is
`65bd621e09d2e03f591ebb6ee3d8e6e57aa14980ea5bc1ca35f8d3f8662a0c90`.

| Frozen clause | Exact Aquila evidence | Decision |
| --- | --- | --- |
| (1) Tool-grounded typed top, clock/reset and resolved parameters | The pinned Verilator JSON-only receipt identifies one 21-port `aquila_top`, one-bit input `clk_i`/`rst_i`, exact directions and widths including three 256-bit cache-line data ports, and tool-resolved `HART_ID=0`, `XLEN=32`, `CLSIZE=256`. Config, checkout HEAD, patch, 27 ordered sources, includes, argv, provenance and raw JSON/meta hashes are checked by the source/top admission. | Met for this saved, exact native top. No general variant is inferred. |
| (2) Protocol detection separate from mapping, unknown/unsupported instead of Wishbone fallback | `AquilaNativeTopAdmission` returns pinned roles, parameters and unsupported device/cache-line/AXI-bridge features, but no independent `ProtocolDetection`. `core/observed_protocol.py` has a separate pinned native detector for NEORV32, not Aquila; generic port detection recognizes finite standard signatures and otherwise returns `unknown`. The native source association is a map/role receipt, not a standalone protocol classification. | **First missing clause:** no source-pinned Aquila native/custom protocol result independent of those associations. Do not label it AXI or Wishbone. |
| (3) Actual role topology reconciles `two_memory` without physical-RAM inference | The admission returns `observed_split_roles`: IMEM instruction, DMEM plus byte select data, device/base-address other, and separate scalar clock/reset. Authored `two_memory=true` agrees with those external origins; `physical_storage=unknown` remains explicit. Independent responders observed first fetch and load, then the corrected repeated-fetch responder observed load at address 0 and store at address 4 with separate done pulses and the loaded data word. | Met as native external role topology only. Request evidence does not prove physical storage, cache/device behavior or AXI bridging. |

**Decision:** do not certify even the finite Aquila native profile as a
complete P2-A selection yet. Add one separate, fail-closed pinned
`native/custom` protocol classifier over the admitted exact source/tool
receipt, with an Aquila-specific profile identifier and unknown/unsupported
on changed evidence. Keep role mapping in the existing admission. Once the
classifier and the current role result are independently checked together,
finite native P2-A certification can be reconsidered. General Dual AXI,
physical RAM count and parent M2 remain Open. The native-to-AXI bridge
contract remains a design candidate, not an observed protocol conversion.

No production source, frozen checklist or ledger changed. No tests, HDL
tools, simulator or model ran for this review.
