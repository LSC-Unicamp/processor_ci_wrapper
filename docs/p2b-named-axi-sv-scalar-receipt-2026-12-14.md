# Named SV AXI clock/reset rendered receipt

On Wrapper foundation `1bef31e`, named true AXI4-Lite and simple AXI4
Single/Dual profiles already checked source-side one-bit `clk_i` and `rst_ni`
ports and their rendered channel edges. The channel checks omit both scalar
Processor edges and adapter clock/reset edges. A generated
`.rst_ni(rst_core)` regression could therefore retain every checked channel
association while reversing the selected core's active-low reset.

The new finite SV receipt reads the generated wrapper before staged
validation and promotion. It requires exactly one `Processor` instance with
`.clk_i(clk_core)` and `.rst_ni(~rst_core)`. For
AXI4-Lite it requires `.ACLK(clk_core)` and `.ARESETN(~rst_core)` on the
selected core adapter, plus the data adapter for Dual. For simple AXI4 it
requires `.clk(clk_core)` and `.rst_n(~rst_core)` on the selected core
adapter, plus the data adapter for Dual. Duplicate, missing, malformed, or
changed selected scalar associations reject. The returned receipt records
the generated file SHA-256 and exact edges. Only named true SV profiles call
it; omitted, false, unprofiled true, and VHDL routes retain their prior path.

Risk was medium because this tightens the named selected SV render path.
The first pure run exposed a hook scope mistake: `_build_wrapper` referenced
a preflight local. The hook now reads the selected interface object already
available in that function. The final focused pure run passed seven cases:
all four named SV profiles, a Processor reset-polarity mutation, a Dual data
adapter reset-polarity mutation, and omitted/false/unprofiled bypass. Top
observation and later validation were mocked in these pure cases. No HDL
compiler, simulator, model, or broad suite was run.

This receipt checks rendered scalar connections, not adapter state or reset
timing. The VHDL scalar path and other public profiles remain outside it.
Frozen P2-B and parent M2 remain Open; the checklist and ledger did not change.
