# Pinned Aquila SIMULATION source association

Foundation: Wrapper `d3aee13`. The finite receipt in
`core/aquila_source_association.py` pins the local 202-case Aquila config
SHA-256 `5cfef5d34d1811590973eb966f33e1f5f099b7c6578d31c13fa822cc2dae959e`,
checkout HEAD `2e3cdbb2f2e9b794d8eebe3278250f52ecc2acb6`,
27 ordered config-selected source hashes, two include roots and patch SHA-256
`d41ea7e87650f9af56ac917e0fe3956acdcda1543126b018d721cf5c57063af9`.
It checks the source files as regular in-checkout inputs and requires the
known conditional patch associations. A changed selected source rejects the
receipt before returning any roles.

For the exact `SIMULATION` patch branch, the source associates
`p_i_strobe/p_i_addr` with `M_IMEM_strobe_o/M_IMEM_addr_o` and returns
`M_IMEM_done_i` to `p_i_ready`. It separately associates
`p_d_strobe/p_d_addr/p_d_rw/p_d_byte_enable` with the `M_DMEM` request
signals and `sim_data_sel_o`, returning `M_DMEM_done_i` to `p_d_ready`.
These are instruction-origin and data-origin source labels. The receipt
keeps device and cache-line behavior unsupported and physical storage
`unknown`.

One focused pure test passed against the pinned local checkout and rejected
a selected-source digest mutation; `py_compile` and diff checks passed. No
Verilator, simulator, wrapper generation or transaction evidence was
collected. The current Aquila config is still a multi-file patched native
source selection, so this receipt neither meets the named AXI4-Lite/simple
AXI4 Dual exact-port admission nor closes frozen P2-A clause (3). A future
bounded bridge needs first accepted instruction and data requests with
independent responses before reconciling its authored `two_memory=true`.
