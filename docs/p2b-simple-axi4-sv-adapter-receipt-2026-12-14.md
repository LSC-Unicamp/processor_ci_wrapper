# Named simple AXI4 SV adapter binding receipt

At Wrapper foundation `2696450`, the named true
`simple32-id4-onebeat-okay-v1` public Single and Dual routes already admit
selected tops, complete Processor endpoint sets, and scalar clock/reset
associations. They did not compare the generated adapter port maps after
rendering. A same-width adapter-only channel swap could pass those earlier
checks.

The new pre-validation receipt requires exactly one selected
`u_axi4_to_wishbone_simple` instance for Single and that instance plus one
`u_data_axi4_to_wishbone_simple` for Dual. For each instance it checks the
exact `ADDR_WIDTH=32`, `DATA_WIDTH=32`, `ID_WIDTH=4`, and
`ACCEPTED_HANDSHAKE_OPT_IN=1` parameters; all twenty-one simple AXI4
channel identities; eight Wishbone edges; and `clk=clk_core` with active-low
`rst_n=~rst_core`. In Dual, the data adapter must use distinct `DATA_AXI_`
channels and `data_mem_` Wishbone nets. The receipt stores the candidate
SHA-256 and separate ordered maps for each instance. Missing, duplicate,
extra, malformed, and changed edges reject before staged validation.

Risk is medium because named generated paths become stricter. One focused
pure module passed thirteen cases, including same-width AWADDR/WDATA and
primary/data role swaps, missing or duplicate data instances, missing
Wishbone edges, and Single/Dual omitted and false compatibility. The
unprofiled true selection retains its earlier profile-required preflight
rejection. An initial negative test incorrectly expected that path to
render; the expectation was corrected to the existing rejection and the
focused suite passed. Top observation and validation were mocked, and no
HDL compiler, simulator, model, or broad suite ran. Syntax and diff checks
were applied to the scoped change.

This receipt proves the generated adapter associations only. It does not
prove runtime protocol behavior, physical storage, or VHDL adapter maps.
P2-B remains Open. The frozen checklist and ledger are unchanged.
