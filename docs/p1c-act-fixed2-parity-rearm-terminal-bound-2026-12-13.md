# Fixed2 parity/rearm completion boundary

The one corrected-copy fixed2 I-sw build/run exited zero in 15.914/0.056
seconds. The private wrapper SHA-256 is
`a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20`;
the corrected same-field-rearm memory top SHA-256 is
`cd0a3fc8644bdeda1ffd0f044bbe381b97cc8bd0119767cb314237841291bde0`.
Preflight found 18,757,012 KiB available memory and 13,834,903,552 free
`/tmp` bytes; peak child RSS was 346,660 KiB and scratch was 183,282,841
bytes. The validator reached tohost `0x0001A3A0 = 1` at half-cycle 16,006.

The sampled fixed2 schedule had no mismatch: 1,999 CORE grants and 530 DATA
grants. All read responses matched replay state, 52 printer bytes matched,
and 110 final touched RAM words replayed without mismatch. The RVFI stream
matches the accepted zero-delay I-sw receipt exactly through retirement
1,823. The runner nevertheless reports `captured_nonpass` because its
bus/RVFI comparator sees 163 ACKed DATA writes but only 162 retired writes.
The sole unmatched bus edge is the terminal tohost write of one at tick
8,006; the private C++ harness stops immediately on that bus ACK, before
the corresponding instruction can retire. This is a terminal capture timing
boundary. No earlier architectural or read/write data mismatch was found.

The immutable compressed report SHA-256 is
`cdb291b930be87148baa894b791a22d112cf14074b11bc053dee40c00684d9e9`;
the compressed raw stdout SHA-256 is
`29383c2cedc9f7b9ff1059ccc0adcd270bc797ae7e4c73b0e607b284c4a6b9dc`
(uncompressed SHA-256
`043336f734559cd605967cf4001a897305a8171ca16f6454cc8877f91a97ebd4`).
The next private harness check must drain a finite interval after the tohost
ACK until the accepted terminal store retires, then reject any extra bus
write or nonmatching RVFI event. It requires a separately bounded run; this
receipt alone does not close T07/T08 or P1-C. Historical receipts and frozen
criteria remain unchanged.
