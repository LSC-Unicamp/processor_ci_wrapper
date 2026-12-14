# Selected simple AXI4 Single alignment guard

The named `simple32-id4-onebeat-okay-v1` route declares 32-bit aligned
requests. Its earlier selected adapter accepted an unaligned AW or AR and
forwarded the raw byte address to Wishbone. The selected sink had no lane
definition for that address. This was a concrete P4-A unsupported-feature
gap, independent of the processor signature.

The default-off `SINGLE_ALIGNED_ADDR_GUARD` is enabled only by the named
selected simple AXI4 Single public route, in both SV and VHDL. After both
write channels have handshaken, an unaligned AW produces a held B response
with the accepted ID and `SLVERR`, without starting Wishbone. An unaligned
AR produces a held R response with the accepted ID, `SLVERR`, zero data and
no Wishbone request. Reset clears either error state. The guard does not
alter legacy, omitted-option or explicit-false generated wrapper bytes.
An authored `unaligned` capability request is rejected at preflight; it
does not silently widen the named profile.

The focused [SV/VHDL fixture](../tests/test_p4a_simple_axi4_single_alignment_guard.py)
passed 2/2 in 5.10 s. It checked invalid write and read handshakes, IDs,
held responses under backpressure, zero invalid read data, zero Wishbone
requests or ACKs on both invalid requests, reset clearing an outstanding
error response, then an aligned write and read with a delayed independent
ACK and exact counts. Adapter SHA-256 pins were SV
`c882acb3ef8e5d0188de4fc14c2272b6c3b3d315f0447317f014988e0c5d1fdc`
and VHDL
`138585911aab4a9e51264c3b1d563243e984f48ce4b87d37a0ff3e06a7e8c551`.

The directly affected [public P2 Single repeat](../tests/test_p2c_simple_axi4_single_public_promotion.py)
passed 2/2 in 11.06 s, including candidate validation and source-drift
known-good preservation. Current selected candidate SHA-256 pins were SV
`8637de6afdf17bbfc21f9e138caba6a4fa1a7ae52e5a578ad7312aff81fe2dcf`
and VHDL
`880cf38d090df06417b33be357a219e21dbac589a96ae2b8dd98afc054c2eb60`.
The capability profile pure suite passed 45/45. Omitted and explicit-false
generated SV and VHDL hashes matched the pre-change parent baseline
exactly. Python syntax and diff checks passed.

This checkpoint is finite: one selected 32-bit Single request profile,
one invalid address per channel, and one aligned recovery per language.
Earlier direct ordering and reset receipts remain pinned to their earlier
adapter bytes. Other active literal source pins require separate current
source requalification before treating those commands as passing. The
frozen checklist and gate denominator are unchanged; P4-A ledger status
remains for independent review.
