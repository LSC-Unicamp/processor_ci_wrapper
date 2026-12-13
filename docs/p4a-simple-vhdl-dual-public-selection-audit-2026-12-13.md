# Generated VHDL Dual simple AXI4 selection boundary

Source-only audit at Wrapper foundation `7ac8c0d`. This records a finite path to one selected generated-wrapper check under frozen P4-A. It does not select or qualify Dual AXI4.

| Pinned source | SHA-256 |
| --- | --- |
| `main.py` | `cd5f4372e718864be77278d8a2bda3fdc80b551b937315a0e8e41d1dd9b36606` |
| `core/make_wrapper.py` | `3c953672e8e27faf0dcedb683330d8c89188a122e826e0ebdc514e81068410c9` |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` |
| `core/hdl_process.py` | `3d2dbf3afd80c8138a073df88eff12d7939e4fe4a3cdeec556e2f93acdbed23e` |
| `templates/wrapper_vhdl.j2` | `178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3` |
| `internal/axi4_to_wishbone.vhd` | `b61b95769115229dafab953d4ffa0e09ceafa6059b9c2d62d8efb920a991609c` |
| `internal/verification_top.vhd` | `08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc` |

## Exact current boundary

`main._preflight_accepted_handshake_opt_in` accepts an authored flag only for generated SV AXI Single, and rejects VHDL or Dual even when the flag is false. `main._build_wrapper` passes its selected feedback option only to the SV instance renderer. `generate_instance_vhdl` has an AXI-Lite feedback guard but no simple AXI4 equivalent. Without a new exact guard, a Processor input such as `DATA_AXI_AWREADY` can follow the general unmapped-input fallback instead of the adapter signal.

`generate_wrapper` sends each simple VHDL AXI4 snippet from `core/bus_defines.py` entirely to `bus_adapter`. The template expands that field after architecture `begin`, although both snippets start with `signal` declarations. The template's `bus_adapter_declarations` field already exists before `begin` and is used by selected AXI-Lite paths. The simple AXI4 core and DATA snippets each have one distinct instance marker, `u_axi4_to_wishbone_simple :` and `u_data_axi4_to_wishbone_simple :`; a true-only split can require each marker exactly once and put declarations before `begin` while keeping each instance after it. Both instances currently omit `ACCEPTED_HANDSHAKE_OPT_IN` and therefore select the legacy early-request branch. The DATA instance maps its Wishbone outputs and ACK to `data_mem_*`, separately from the core instance's `core_*` role; that textual separation needs an emitted-wrapper assertion and an independent two-sink runtime check.

The two 32/32/4 snippets together have 20 adapter-to-Processor feedback inputs: per role `AWREADY`, `WREADY`, `BID[3:0]`, `BRESP[1:0]`, `BVALID`, `ARREADY`, `RID[3:0]`, `RDATA[31:0]`, `RRESP[1:0]`, and `RVALID`. The Processor-to-adapter outputs per role are `AWID[3:0]`, `AWADDR[31:0]`, `AWVALID`, `WDATA[31:0]`, `WSTRB[3:0]`, `WVALID`, `BREADY`, `ARID[3:0]`, `ARADDR[31:0]`, `ARVALID`, and `RREADY`. `generate_instance_vhdl` already checks exact selected AXI-Lite feedback input type, direction and case-insensitive name, and also guards Dual output roles; the simple AXI4 selection needs its own fixed-width table, case-insensitive unique mapping, exact input/output directions and types, and no core/DATA aliases. Clock/reset identity and active-low polarity need explicit checks for the selected Processor source.

The VHDL validator imports caller `files_list` plus generated wrapper, bundled memory, top and testbench. It does not add `internal/axi4_to_wishbone.vhd` automatically. A selected public job must include that exact adapter source in its pinned VHDL input set, or fail before promotion when it is absent or has changed. A model-free `--validate` of a manually edited wrapper can compile the adapter only when the caller supplies it; that does not select the generated path. Existing adapter-only VHDL handshake evidence proves the default-off branch for one fixture, not generated Dual bindings.

## Finite next check

1. Add true-only authored `accepted_handshake_opt_in` for generated VHDL AXI Dual with explicit 32-bit address/data and 4-bit ID metadata. Reject malformed, unselected, overlay/typed, wrong-bus/width/topology and cross-role mappings before staging. Keep omitted output bytes unchanged; document whether explicit false is accepted as legacy for this topology.
2. Split both pinned snippets at their exact instance markers into declarations and instances, and forward `ACCEPTED_HANDSHAKE_OPT_IN => true` to exactly two adapters. Fail closed when a marker, generic boundary or role-specific Wishbone association changes. Require the selected VHDL adapter source in the effective compile set.
3. Use one fixed generated VHDL Dual wrapper with a synthetic Processor offering core AW before W then AR and DATA AR then AW before W. Give CORE and DATA separate delayed-ACK Wishbone sinks with different addresses, data and masks. At each rising edge compare accepted AXI handshakes against the first Wishbone request; require no pre-handshake request, stable fields through each delay, exact per-role request/ACK/B/R counts, held responses, and no cross-role ACK or data. Pin generated wrapper, source, effective GHDL argv, log and first mismatch. Use one resource-gated analysis/elaboration/short run; do not infer general fairness or AXI4 support from it.

P4-A stays Open. The frozen gate still requires declared supported variants across widths, topology, stalls, reset, masks, errors and unsupported-feature rejection. This report changed no production source, test, ledger or simulator state.
