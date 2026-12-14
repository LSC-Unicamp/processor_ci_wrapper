# Named simple AXI4 VHDL adapter map receipt

Foundation: accepted Wrapper `d6e7a59`. The named VHDL Single/Dual routes
already check exact Processor channel edges and generated adapter clock/reset
scalars. The selected simple AXI4 adapter source in `core/bus_defines.py`
also emits 21 AXI channel ports, eight Wishbone ports, and four generic
actuals per adapter. The new receipt checks those actual generated adapter
maps before validation or candidate promotion.

Single requires exactly one `u_axi4_to_wishbone_simple` instance. Dual
requires that primary instance and one `u_data_axi4_to_wishbone_simple`
instance. Each must emit `ADDR_WIDTH => 32`, `DATA_WIDTH => 32`,
`ID_WIDTH => 4`, and `ACCEPTED_HANDSHAKE_OPT_IN => true`. Every primary
AXI port maps to its same-named net and every DATA adapter AXI port maps to
its distinct `DATA_` net. The eight `WB_*` ports map to their respective
`core_*` or `data_mem_*` nets; clock and reset remain `clk_core` and
`not rst_core`. Missing, duplicate, extra, cross-role or changed associations
fail closed. The existing scalar receipt also verifies exact adapter roles.

The one focused pure module rendered both selected profiles and rejected a
same-width primary AWADDR/WDATA swap, a DATA-to-primary AWADDR swap, wrong
Wishbone address, missing and duplicated channel edges, changed generic,
and missing or unexpected data adapter. A public selected Single mutation
after generation rejected before simulation validation and preserved its
known-good wrapper. Omitted and explicit-false Single/Dual outputs remained
byte equal and bypassed the receipt.

```text
python -m pytest -q --tb=short tests/test_p2b_simple_axi4_vhdl_adapter_receipt.py
6 passed
```

No HDL compiler, simulator or model ran. This receipt covers only the
declared simple AXI4 VHDL generated bindings. Adapter state and protocol
timing remain separate, and P2-B stays Open. The frozen checklist and ledger
were not edited.
