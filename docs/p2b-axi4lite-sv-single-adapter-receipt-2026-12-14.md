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

This receipt proves only the selected generated port associations. It does
not prove adapter state or protocol timing. VHDL Single and both AXI4-Lite
Dual and simple AXI4 Single/Dual adapter channel maps still require their
own finite rendered admission. P2-B and parent M2 remain Open; the frozen
checklist and ledger are unchanged.
