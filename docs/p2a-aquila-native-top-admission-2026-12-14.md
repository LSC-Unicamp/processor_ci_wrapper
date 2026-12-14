# Pinned Aquila native-top admission

Foundation: accepted Wrapper `db57766`. This source-only increment composes
the [Aquila SIMULATION source-association receipt](p2a-aquila-source-association-checkpoint-2026-12-14.md)
with the immutable [saved Verilator JSON checkpoint](p2a-aquila-json-observation-2026-12-14.json)
(SHA-256 `65bd621e09d2e03f591ebb6ee3d8e6e57aa14980ea5bc1ca35f8d3f8662a0c90`).
The public helper rechecks the current config, checkout HEAD, 27 ordered
source files, two include roots and patch through the source receipt. It
opens and hashes the saved checkpoint as a regular no-follow file before
parsing those same bytes. No public Wrapper route is changed.

The pure admission requires the original 27 source digests in order, pinned
config/patch/checkout and patched-top SHA-256 values, exact JSON-only
`-DSIMULATION` argv, successful tool status, raw JSON/meta hashes, source
provenance, the `RISCV_CORE0 : core_top` child, all 21 exact top ports with
their directions, widths and source lines, and three tool-resolved integer
parameter values: `HART_ID=0`, `XLEN=32`, `CLSIZE=256`. Any changed field
rejects before roles are returned. The source associations independently
identify instruction origin on `M_IMEM` and data origin on `M_DMEM`.

The resulting finite topology labels four `M_IMEM` ports **instruction**,
six `M_DMEM` ports plus `sim_data_sel_o` **data**, and the seven `M_DEVICE`
ports plus `base_addr_i` **other**. Clock and reset retain their scalar
groups. Authored `two_memory=true` agrees with distinct external role
groups; `physical_storage=unknown` remains explicit. `M_IMEM_data_i`,
`M_DMEM_data_o` and `M_DMEM_data_i` are each **256 bits** in the saved tool
observation. The admission marks device behavior, cache-line conversion and
any AXI bridge unsupported.

Risk was medium evidence admission. One focused pure test passed with
mutations of a width, name, direction, parameter, ordered source hash,
patched source hash, `SIMULATION` argv, port provenance and source-role
association. A separate read-only local call against the exact current
checkout returned `admitted` and the expected topology. Syntax and scoped
diff checks passed. No Verilator rerun, simulator, model, production edit,
or broad suite was used.

This is a pinned native source/topology admission. It does not establish a
first accepted request, response timing, cache-line word selection,
`M_DEVICE` routing, named AXI4-Lite/simple AXI4 Dual support, or physical
RAM count. Raw Verilator JSON and meta files remain in the private
`/tmp/p2a-aquila-json-observation-d3aee13` evidence root; the committed
checkpoint contains their hashes and extracted fields. P2-A remains Open.
The frozen checklist and ledger are unchanged.
