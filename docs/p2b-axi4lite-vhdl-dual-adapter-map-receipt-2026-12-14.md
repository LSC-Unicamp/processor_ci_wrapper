# Named AXI4-Lite VHDL Dual adapter map receipt

Foundation: accepted Wrapper `049e8dc`. The generated VHDL Single adapter
receipt checks its full map. Named Dual already checks the Processor's 38
channel edges and both adapters' scalar clock/reset bindings, but a same-width
primary/data channel swap in either generated adapter could pass those checks.

The Dual receipt runs after wrapper generation and before validation or
promotion. It requires exactly one primary and one DATA AXI4-Lite adapter,
each with `ADDR_WIDTH => 32`, `DATA_WIDTH => 32` and
`DECOUPLED_WRITE_OPT_IN => true`. It checks each adapter's complete port
map: 19 role-specific AXI4-Lite channel nets, nine role-specific Wishbone
edges including `core_err`/`data_mem_err`, and its clock/reset association.
The existing VHDL scalar receipt also verifies the one-bit
`DATA_ACLK <= clk_core` and `DATA_ARESETN <= not rst_core` drivers. Missing
or duplicated adapters, ports or generics fail closed. The Single receipt
now also compares its three emitted generic values rather than checking only
that a generic map exists.

One focused pure module rendered the selected Single and Dual fixtures and
rejected primary/data AWADDR swaps, a DATA WDATA/AWADDR swap, a DATA Wishbone
address substitution, a wrong DATA generic, a missing or duplicate DATA
adapter, and a changed intermediate reset driver. A public Dual generated
wrapper with DATA AWADDR wrongly connected to primary AWADDR was rejected
before simulator validation; the prior known-good destination remained intact.
The existing Single positive, negative and omitted/false/unprofiled controls
still pass.

```text
python -m pytest -q --tb=short tests/test_p2b_axi4lite_vhdl_single_adapter_receipt.py
8 passed
```

No HDL compiler, simulator or model ran. This is one exact named VHDL Dual
generated-binding receipt, not stateful AXI4-Lite behavior or general adapter
qualification. P2-B remains Open and the frozen checklist/ledger were not
edited.
