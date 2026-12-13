# Fixed2 parity control and identical-request stall

One source-pinned private CV32E40S wrapper copy changed only the four OBI
grant/response-valid parity tie-offs to odd-parity complements. The private
wrapper SHA-256 is
`a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20`;
the original SHA-256 is
`e2e78b35e7a46cfce55f3d2a5c7d106a60ef4efe4f32a7c6e6f181fb8714b3b2`.
The fixed2 memory top remained
`b41ecfbf7198bef770945b9eb5e24958740646a5fb1b56f8e5e96a0b8554c751`.
The one Verilator build/run exited zero in 16.002/2.434 seconds, with
348,620 KiB peak child RSS and 183,283,216 scratch bytes. Preflight found
18,731,852 KiB available memory and 13,880,647,680 free `/tmp` bytes.

The parity change clears the initial instruction-integrity failure. Ordered
RVFI retirements match the accepted zero-delay I-sw reference exactly through
order 1,333. CORE has 1,439 accepted ACK edges, DATA 403; read responses,
105 bus/RVFI stores and the sampled fixed2 ACK schedule match. The next
reference retirement at order 1,334 never arrives, and tohost stays zero.
At tick 5,764, the private scheduler grants a correct CORE read for address
`0x00001E58`. The core continues asserting the same request fields from tick
5,765 through the timeout. The scheduler's old `served && same` rule blocks
another ACK indefinitely. The zero-delay reference reads the same address
twice on its control-flow path. This is a private delayed-responder model
defect: the selected OBI core can issue a new request with identical fields
immediately after an accepted grant. Future scheduling must rearm for every
new request/grant handshake, even when fields stay equal, while maintaining
one response per accepted handshake. This negative control does not qualify
the original wrapper or T07/T08.

The immutable compressed report SHA-256 is
`e01fa39aa64e81eebe8f2ca170b2878a2403d62324bde6665fc99eeb5bd6096f`;
the compressed raw stdout SHA-256 is
`9789091b6fa4ae7e5efd1d0f81ddcd934f02ac14fc4face4739053e6e3721204`
(uncompressed SHA-256
`33a732ef19ce28243b27e91e076cfeb60106612c31ea8a9bf0256f4d7be1cd1b`).
The original fixed2 and zero-delay receipts remain unchanged; frozen checks
and statuses remain Open.
