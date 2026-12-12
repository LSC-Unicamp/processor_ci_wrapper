# Selected AXI-Lite core feedback width guard

This finite correction is based on Wrapper commit `af5a7d6` and applies only
to the public single-core SystemVerilog AXI-Lite
`decoupled_write_opt_in=true` path. The existing path checked eight exact
feedback names, directions, and unique mappings, but did not compare their
Processor input widths with the selected 32-bit adapter. A wrong-width input
could therefore pass the checked binding.

`generate_instance` now requires `AWREADY`, `WREADY`, `BVALID`, `ARREADY`, and
`RVALID` to be one bit, `BRESP` and `RRESP` to be two bits, and `RDATA` to be
32 bits. Unknown packed bounds and unpacked dimensions are rejected. The
guard runs before instance rendering. Omitted/false selection retains the
legacy route and byte output.

The new pure test checks all eight correct connections and rejects wrong,
symbolic, and unpacked widths. Existing pure public-route, direct-renderer,
and feedback binding tests pass: 53 cases total. No HDL tool, simulator, or
model was run. The source SHA-256 after this change is
`075ef7a4041bdbd9184d67d78b7be4460ec26c7b6d88df3ad27d6cd67766d883`.
Existing executable fixtures pin older source bytes and require a separate
requalification before their behavioral evidence can be applied to this
revision. P2-B and P4-A stay Open; VHDL and dual true selection remain
unsupported, and broader AXI-Lite protocol behavior remains unqualified.
