# Selected public VHDL AXI4-Lite dual error response

Foundation: `74efb155e64a6ca85afc3dcb13afee00b54c49cb`.

The selected true-only VHDL dual route now exposes `core_err` and
`data_mem_err` as separate Wishbone inputs and binds each to its own adapter's
`wb_err_i`. The previous tie-offs prevented either adapter from receiving an
error ACK. The omitted and explicit-false routes remain byte identical and
retain the original zero tie-offs. The two new true-only input ports default
to `'0'`, so existing selected callers that omit them retain the old error-free
behavior; a caller can provide independent error signals for both roles.

The focused pure check passed. The first private GHDL analysis, elaboration,
and run passed after launch preflight: MemAvailable 24,230,383,616 bytes and
`/tmp` free 15,814,303,744 bytes. The generated source, wrapper, and bench
SHA-256 values were `57c759ee6f72998cd160569f0ce3c2665e750766303572162b1aa49ee882a274`,
`8c45b321d11c654e5d9f511642f8446547eb96fdf62f711fe568a0d092446a55`,
and `317628f8384f39afe097002042f853318579519319e9a9de4d12f04a036c9b80`.
The exact commands and raw output are retained in
`/tmp/wrapper-vhdl-dual-error-run/test_selected_dual_error_gener0/checkpoint.json`.
The analysis, elaboration, and run had peak process RSS of 7,208, 8,804,
and 12,540 KiB; final scratch use was 26,111 bytes.

A compatibility review then added the two `'0'` defaults. One authorized
final requalification on those exact template bytes passed both pure and HDL
checks after MemAvailable 24,220,618,752 bytes and `/tmp` free 15,813,922,816
bytes. The final wrapper SHA-256 is
`ca88a7f68972c59bed8f8461b345f63c61cecbbafc719719a1e21c66fe4843e7`;
the source and bench hashes above are unchanged. Its exact GHDL argv/output is
in `/tmp/wrapper-vhdl-dual-error-final/test_selected_dual_error_gener0/checkpoint.json`.
Analysis, elaboration, and run peak RSS were 7,860, 8,948, and 12,520 KiB;
final scratch use was 26,137 bytes. The first result is retained separately.

The independent core sink accepted one write and one read at checked addresses,
data, and write mask; the independent data sink accepted one read at its
different address. Both returned delayed ACK with error asserted. The Processor
observed write `BRESP=SLVERR`, core and data `RRESP=SLVERR`, held B/R VALID while
READY stayed low, and exact AW/W/B/AR/R and data AR/R counts. The final bench
marker at 280 ns recorded core requests/ACKs 2/2 and data requests/ACKs 1/1.

This fixture covers three selected transactions and the public generated
simulation wrapper. It does not qualify other widths, topologies, reset/error
interleavings, production selection defaults, or full AXI4-Lite behavior.
P2-B and P4-A remain Open; the frozen ledger is unchanged.
