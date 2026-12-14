# Named AXI4-Lite SV Single rendered adapter receipt

At Wrapper foundation `c305d39`, named true
`lite32-serial-okay-cancel-v1` SV Single generation already checked its
21 source endpoints, 19 Processor channel identities, and Processor/adapter
clock and active-low reset edges. The generated adapter channel map itself
was not admitted after rendering. Swapping its two 32-bit `AWADDR` and
`WDATA` net expressions could retain those earlier checks while changing
the selected connection.

The new pre-validation receipt requires one `u_AXI4Lite_to_Wishbone` instance
and no data adapter. It checks the exact `ADDR_WIDTH=32`, `DATA_WIDTH=32`,
and `DECOUPLED_WRITE_OPT_IN=1` parameters; all nineteen AXI4-Lite channel
identity edges; `ACLK=clk_core` and `ARESETN=~rst_core`; and the nine
Wishbone edges, including the selected `wb_err_i=0` default. Missing,
duplicate, extra, malformed, or changed associations reject before the
mocked validator. The receipt records the generated candidate SHA-256 and
the ordered parameter/edge map. Omitted, false, unprofiled true, VHDL,
and Dual paths do not call this receipt.

Risk was medium because one selected generated binding becomes stricter.
One focused pure module passed five cases: exact selected render, an
adapter-only same-width AWADDR/WDATA swap rejected before validation,
duplicate and missing adapter edges, an unexpected data adapter, and
omitted/false/unprofiled bypass. The selected top observer and staged
validation were mocked; no HDL compiler, simulator, model, or broad suite
ran. Python syntax and staged diff checks were used for the source change.

## Named SV Dual extension

At the accepted Single receipt `0ec23c5`, the named true Dual route had a
selected-top, complete Processor endpoint, and scalar receipt, but no
post-render adapter port-map receipt. This extension requires exactly one
primary and one data `AXI4Lite_to_Wishbone` instance. It compares each
instance's three exact parameters, clock and active-low reset, nineteen
channel edges, and nine Wishbone edges. The primary AXI channels remain on
unprefixed nets, while the data adapter uses `DATA_` nets. The Wishbone
edges remain on their distinct `core_` and `data_mem_` nets, including
`core_err` and `data_mem_err`. Both selected adapters receive `clk_core`
and `~rst_core`; the data adapter may not retain the compatibility
`DATA_ACLK` or `DATA_ARESETN` expressions. The receipt stores the generated
wrapper hash and separate ordered maps for both instances. Missing,
duplicate, extra, malformed, or swapped edges reject before validation.

Risk is medium because the named Dual generated route now fails closed on
its rendered wiring. The focused pure module passes eleven cases after a
parameter-block parsing correction. Controls cover selected Single and
Dual, same-width primary/data and data AWADDR/WDATA swaps, missing and
duplicate data instances, and omitted/false/unprofiled bypass for both
memory profiles. The selected top observation and validator were mocked;
no HDL compiler, simulator, model, or broad suite ran. Syntax and scoped
diff checks completed.

These receipts prove generated adapter associations only. They do not prove
adapter state, protocol timing, or physical storage. VHDL AXI4-Lite and
simple AXI4 adapter channel maps remain separate work. P2-B and parent M2
remain Open; the frozen checklist and ledger are unchanged.
