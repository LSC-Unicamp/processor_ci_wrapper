# Fixed2 ACT terminal retirement control

The immutable corrected-parity, corrected-rearm I-sw receipt in
`p1c-act-I-sw-00-fixed2-parity-rearm-2026-12-13.json.gz` has a passing
tohost value and exact read/final-memory checks, but its capture stops with
163 accepted DATA writes and 162 RVFI stores. The one unmatched write is the
terminal tohost store of 1. It is a capture boundary, not evidence that the
store retired or that the selected wrapper is qualified.

This private follow-up is restricted to the same I-sw-00 fixed2/parity fixture.
The observed top `cd0a3fc8644bdeda1ffd0f044bbe381b97cc8bd0119767cb314237841291bde0`
becomes `36c114a784dd4a136295b0563128dd9beb9c25a9b9732b02768f4eb2520d172e`.
It exports a terminal-retirement pulse only when valid RVFI has a nonzero
memory write mask, address 107424 and data 1. The C++ monitor
`05121b6fa05a1f4d67f8e885019db4885db96c06675a01f77689d830a3c3c830`
becomes `fa161b6fba0236e8109490b08b89c40315f87d31cbff7aaeb3bed958940e5ce8`.
It arms only on an accepted DATA ACK for that tohost write. It dumps final
state after the matching retirement, or reports a distinct timeout after 64
half cycles. The original raw receipt and zero-delay top are unchanged.

The pure control checks exact source hashes, the accepted-ACK marker, exact
RVFI predicate, finite timeout and rejection of altered source. Nine directly
implicated pure tests passed. One real compile/run is still needed to verify
that the terminal store retires and that accepted bus writes match RVFI stores
without an extra write. Sail signature words were already preloaded in the
ACT ELF, so equality of all signature words alone is not execution evidence.
