# Selected simple SV AXI4 forward-port contract

Foundation `24fab63`. The selected generated SystemVerilog simple AXI4
`accepted_handshake_opt_in=true` path already required ten exact Processor
feedback inputs per CORE role, plus ten per DATA role for Dual. This change
adds a source-port check for the eleven signals driven **from** each Processor
role to its adapter: `AWID[3:0]`, `AWADDR[31:0]`, `AWVALID`, `WDATA[31:0]`,
`WSTRB[3:0]`, `WVALID`, `BREADY`, `ARID[3:0]`, `ARADDR[31:0]`, `ARVALID`, and
`RREADY`. CORE names begin `AXI_`; Dual DATA names begin `DATA_AXI_`.

The selected renderer requires each expected port exactly once as an output
with a resolved flat width and an authored self-map used exactly once. Missing,
duplicate, input/inout, wrong-width, unresolved, unpacked and aliased mappings
raise before candidate output promotion. Any other source port beginning
`AXI_` or `DATA_AXI_` is rejected on this selected route, including burst,
LAST, error and extra request fields the simple adapter cannot carry. This
also rejects a DATA-prefixed AXI port on selected Single. This is a strict
source-declaration boundary; it does not infer that a connected Processor
implements full AXI4 or that a requested transaction was serviced correctly.

The added pure public-route suite passed **54 cases**. Six controls compare
rendered wrapper SHA-256 values to the pre-change baseline: Single
omitted/false `85708ed65b2ea1e1b39942125d7d08f5501512f49b7bb3990ad0ce9790405d48`,
Single true `c642710b30227bfeb691f542cd7cc04e8b7aa10d8434015f9c8d6e78e14377ee`,
Dual omitted/false `4e2e57fd58693b146126ddb5897f4bb33834fb0297f6988b2cac759be86fc8b7`,
and Dual true `a94272cb61bbd199800f024c0ed7a1b9640e3ccf8ccc4802404c562ed18c7efd`.
The other 48 selected mutations reject before `fixture.sv` exists. Python
syntax compilation and `git diff --check` passed. No HDL compiler, simulator,
model or heavy slot was used. The historical selected-fixture tests pin the
previous `core/make_wrapper.py` SHA; those source identity pins require
separate requalification before those test modules can run unchanged.

Current source SHA-256 pins: `main.py`
`0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653`;
`core/make_wrapper.py`
`53e78077a18c79d9e6ce982efb505e872f554778824b36c357c5dd461a11192e`;
`core/bus_defines.py`
`e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5`;
`internal/axi4_to_wishbone.sv`
`2be27a74afcb64d0a150ff35c9b649f64c1219aa7a92dcbbb233d0516779c5e6`.
The borrowed Single/Dual fixture source tests are pinned at
`a1fdb0c6fe429573f393deb343a05ede6d074c58ea44b446b4510f98dee99a31`
and `e73b33f7c8d865fd5e311547ab49020f0640cba858c7128fdfb0a7fe223c9648`.

P4-A stays Open. This finite check covers exact Processor source ports only;
bursts, LAST and error response remain absent from the simple adapter, and
general widths, reset, ordering, stalls and custom-protocol qualification
remain under the frozen gate.
