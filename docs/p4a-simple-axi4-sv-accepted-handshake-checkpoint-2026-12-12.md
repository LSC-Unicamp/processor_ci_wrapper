# Simple SV AXI4 accepted-handshake option

Foundation `026046264a2412e0924bc88e2497d2034d5b1bad`; original adapter
SHA-256 `4fc2bf8117c14e8395cb50b487951682929d3f463fd3c9fac8900405a5e0d46a`.
The default-off `ACCEPTED_HANDSHAKE_OPT_IN` parameter retains the original
adapter branch. The selected branch buffers AW address/ID and W data/strobe
independently. It launches a Wishbone write after both channels have been
sampled with READY and VALID; a read launches after sampled AR acceptance.
Wishbone fields are registered and held until ACK. BVALID and RVALID remain
asserted until their corresponding READY is sampled.

One independent-sink Verilator binary instantiated both branches. The legacy
branch still presented its first WB write while sampled AW and W handshake
counts were zero. The selected branch accepted AW alone without a WB request,
then accepted W and issued one checked write; it subsequently accepted AR and
issued one checked read. Each WB request remained stable for two sink samples
before an independent ACK. B and R responses held under READY-low and retired
once. Final selected counts were AW=1, W=1, AR=1, WB requests=2, ACKs=2,
B=1, R=1. The exact source pin, compile/run argv, stdout, timing, RSS, and
scratch size are in the adjacent receipt. The sole compile and run passed;
compile time was 5.02 s, peak process RSS 401,648 KiB, and final scratch
size 987,912 bytes.

This is an adapter-local selected profile. It does not prove burst/LAST,
error response, wider widths, reset timing, arbitration fairness, public
generator selection, or full AXI4 support. Existing source-pinned simple
adapter tests must update only their expected SHA after this production edit;
their original legacy timing assertions remain valid as shown here. P4-A
remains Open.
