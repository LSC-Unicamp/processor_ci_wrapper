# F03x selected semantic admission

The true-only public `f03x_checked_binding` route already checks the selected
config, patch, overlay, ordered nine-source inventory, source revision, exact
40-port association, and wrapper generic selection. Its selected pre-render
check now also replays the saved GHDL observation
`p2a-f03x-ghdl-ports-2026-12-10.json` (SHA-256
`379c8fe1a22df89852786fdbb7797b1f683936e77a37366af4b2e713429082f5`).
The replay verifies the successful pinned `ghdl file-to-xml --std=08` source
order, current source hashes, 40 observed names/directions/IEEE logic widths,
four resolved integer generic defaults, accepted role rows, and one-bit
`clk_i`/`rst_ni`. Changed or missing evidence rejects selected rendering.

This exact CPU profile is classified `native/custom`: its CPU request, grant,
and response ports are not classified as Wishbone because the
`PIPELINED_WISHBONE` setting is a wrapper generic. The saved XML supplies
declaration types and widths; reviewed role metadata and the separate source
association check supply roles. It establishes no runtime transaction behavior,
physical RAM count, general VHDL parsing, or support for another F03x source
revision. The omitted route remains unchanged. Frozen P2-A stays Open.

Risk was high selected generation admission. Validation used the two focused
pure modules only: 9 tests and 6 subtests passed. Mutation controls rejected
both saved artifact byte drift and a swapped role even with its test hash
recomputed. Python syntax and diff checks passed. No HDL tool or simulator ran.
