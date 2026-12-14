# Named AXI4-Lite VHDL Single adapter port-map receipt

Foundation: accepted Wrapper `80624c3`. The selected public VHDL Single
route checks all 19 Processor AXI4-Lite channel associations and the emitted
Processor and adapter clock/reset scalars. The generated adapter's other
channel and Wishbone associations remained unchecked after rendering. A
same-width `AWADDR => WDATA` substitution there would leave those earlier
receipts satisfied.

The new receipt reads the private generated wrapper after rendering and
before validation or promotion. It requires exactly one
`u_AXI4Lite_to_Wishbone` instance and no data AXI adapter, then compares its
complete port map: 19 AXI4-Lite channel identities, nine exact Wishbone
connections including `wb_err_i => '0'`, and `ACLK => clk_core` plus
`ARESETN => not rst_core`. A missing, duplicate, extra or changed association
fails closed. VHDL port names and simple net expressions are compared without
case sensitivity; the accepted selected template still determines the
instance and port-map syntax. The hook runs only for the existing named
`lite32-serial-okay-cancel-v1` VHDL Single true selection. Unprofiled true,
omitted and false routes retain their current behavior and bytes.

The later Dual receipt adds an exact Single generic-map check: emitted
`ADDR_WIDTH => 32`, `DATA_WIDTH => 32`, and
`DECOUPLED_WRITE_OPT_IN => true` are required. The focused Single control
rejects a changed opt-in generic without changing default routes.

One focused pure module rendered the selected adapter and rejected a
same-width AWADDR/WDATA swap, missing and duplicate channel edges, an
unexpected data adapter, a Wishbone address substitution, a changed error
constant and a reset expression change. The public mutation runs after
wrapper generation and rejects before simulation validation while preserving
the known-good destination. Omitted and false outputs compare byte equal.

```text
python -m pytest -q --tb=short tests/test_p2b_axi4lite_vhdl_single_adapter_receipt.py
4 passed
```

No HDL compiler, simulator or model ran. The selected adapter's stateful
behavior and other named AXI profiles have separate qualification. P2-B
remains Open; the frozen checklist and ledger are unchanged.
