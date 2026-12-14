# Real-core candidate for the P2-A Dual role gap

Read-only survey at Wrapper `dab24c3`. The local
`RV-Bench/config/cores` directory has 202 JSON configs. Of these, 21 declare
`Custom/Dual`, two declare `Wishbone/Dual`, and none declare an AXI4-Lite or
simple AXI4 CPU interface. Thus no current 202-config selection directly
meets the named Dual profile's exact CPU endpoints.

The strongest local source candidate is **Aquila**, but it needs a new
source-pinned bridge. Its config SHA-256 is
`5cfef5d34d1811590973eb966f33e1f5f099b7c6578d31c13fa822cc2dae959e`;
the checkout is at `2e3cdbb2f2e9b794d8eebe3278250f52ecc2acb6`.
It selects `aquila_top`, 27 files, two include directories, and patch
`Aquila.patch` (SHA-256
`d41ea7e87650f9af56ac917e0fe3956acdcda1543126b018d721cf5c57063af9`).
The original `core_rtl/aquila_top.v` SHA-256 is
`b16e32aa3528c0f8d26e27ad3b1680ebb4809ad4dc5ddec3de076c4544589fbc`.
Its lines 79–92 declare separate `M_IMEM_*` and `M_DMEM_*` strobe, address,
data and completion ports. The pinned patch's `SIMULATION` branch connects
the instruction origin `p_i_strobe/p_i_addr` to `M_IMEM_strobe_o/addr_o`,
and the data origin `p_d_strobe/p_d_addr/p_d_rw` to the `M_DMEM_*` ports;
it also exposes `p_d_byte_enable` as `sim_data_sel_o`. These are source
associations, not an accepted AXI transaction. Aquila additionally has an
`M_DEVICE_*` endpoint and cache-line widths; its config does not declare
one of the named AXI profiles.

The other plausible sources do not close this association. Pinned NEORV32
(`neorv32_cpu.vhd` SHA-256
`2a87a5b55fad502828ba0d20e27629890c9814681223922d9ff1f04b1f3f8ee0`)
exposes distinct `ibus_req_o` and `dbus_req_o` records at lines 91–95, but
its 20-file selected profile is native/custom, not either named AXI CPU
signature. biRISC-V (`riscv_core.v` SHA-256
`139de10a842d757242638a9edff50a5a17c5e6bac9abfc0e55ea08ba73718709`)
has explicit `mem_i_*` and `mem_d_*` ports at lines 59–85, including a
64-bit instruction response; its 19-file config is also Custom/Dual. The
`RISCV-RV32IM-AXI4-Lite-SoC` top instead fetches from an internal
`instruction_mem` and exposes only clock/reset and status at its outer port;
its internal peripheral AXI-Lite master is no Dual CPU boundary.

**Decision:** no currently selected real core can be admitted directly to
the named AXI4-Lite or simple AXI4 Dual CPU profile. The named observers
require one unprepared SV source with no includes or authored parameter
overrides; Aquila's selected source and patch fail that boundary even before
port-name, width and handshake checks. The existing Aquila config note says
signature validation passed, but no saved first accepted instruction or data
request with source attribution was found here. It is not request evidence.

The smallest candidate implementation is a separate, exact Aquila finite
bridge/profile rather than relabeling its native pins. First pin the 27
ordered files, include closure, patch bytes and resolved `SIMULATION`
parameter/width values; define the supported 32-bit request subset and
explicitly reject unbridged cache-line, device, atomic, burst and outstanding
cases. Then bind `M_IMEM` to the primary read channel and `M_DMEM` to the
`DATA_` read/write channel with checked request/response timing. A bounded
one-build, one-short-run probe should record the **first accepted**
instruction request at the patched `M_IMEM_strobe_o` source and primary AR
handshake, its response completion, then one data request at
`M_DMEM_strobe_o` and the matching `DATA_` accepted channel and response.
The instruction word and data operation must be independently checked;
signature alone is insufficient. Only after that source/trace receipt can
the authored `two_memory=true` be reconciled as distinct roles while
physical RAM count remains unknown. No simulation, production code, test,
checklist or ledger was changed in this survey.
