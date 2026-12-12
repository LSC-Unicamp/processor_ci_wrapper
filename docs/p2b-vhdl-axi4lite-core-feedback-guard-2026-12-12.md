# Selected VHDL AXI4-Lite core feedback binding guard

Date: 2026-12-12. Base: clean Wrapper foundation
`69a87f75082df13e5573dd4a6d68e27f34187dbb`. This is a finite P2-B
generated-binding correction for the authored VHDL core-only
`decoupled_write_opt_in=true` route. P2-B and P4-A remain Open.

Before the correction, the VHDL renderer accepted an omitted feedback input
and supplied its generic zero fallback, or emitted a caller expression from
`connections` without checking input mode, width or ownership. The previous
generated-wrapper GHDL case kept all request VALID signals low, so its idle
pass could not exercise this path. The adapter's eight outputs are AWREADY,
WREADY, BRESP, BVALID, ARREADY, RDATA, RRESP and RVALID.

The selected true route now passes a dedicated guard to
`generate_instance_vhdl`. Each of the eight Processor ports must appear once
with its exact name as an input and map to the identically named adapter net;
no alias, literal, missing value, or second case-insensitive owner is
accepted. The required VHDL types are `std_logic` for the five single-bit
signals and resolved `std_logic_vector(1 downto 0)` or
`std_logic_vector(31 downto 0)` for the three multi-bit signals. Symbolic or
reversed ranges fail closed. The flag also rejects a direct call without one
adapter or with dual memory. Omitted and explicit-false routes do not pass
this new flag.

Fifty focused pure tests passed across the new adversarial binding checks and
the directly implicated public SV/VHDL selection tests, with the existing
VHDL HDL case deselected. One public-route negative kept the known-good
wrapper, authored JSON and source bytes unchanged. Rendered fixture hashes
were unchanged from the accepted foundation: omitted and false both 5,294
bytes, SHA-256
`16af3eac944feeda7480783ed47c5205cb50dff0a4c6bb1cdcbbc9ea5cfba70c`;
true 5,330 bytes, SHA-256
`aea40a6c41323e6cce83ccb85c100759933684a36a91849ed708de6de3cfdd12`.
Syntax and diff checks passed. No HDL compiler or simulator ran in this
slice. A generated-wrapper active transaction with an independent delayed-ACK
sink is the next behavior check; it must not infer general AXI4-Lite support
from the current idle or standalone-adapter fixtures.

The production hashes after this change are `main.py`
`535773c986c42597c776ebd7429098bb7e4ae8dd6261e011d7f8dbc200b4bf05`
and `core/make_wrapper.py`
`7a420435d491ebb62c9f8c63f89cf5db4a25b3be89a0bf4347df47da24b9d3d4`.
Saved HDL smoke tests that pin these two files require separate requalification
after integration; their old run evidence is retained.
