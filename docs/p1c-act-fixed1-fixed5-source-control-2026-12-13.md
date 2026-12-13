# Fixed1/fixed5 ACT source control

The accepted private fixed2 I-sw-00 terminal retirement control is extended
only to the same pinned ACT package with fixed1 or fixed5 per-port waits.
Before the terminal monitor, observed-top hashes are
`d3758f528b8923a3d7171f21f1059589c9adfab0df7da093921e64f92093f17e`
and `dd6d2128e7a2ce6f8f3ca04b15ee3df23b80fbd535f0367eaa9c01336b6d9be6`.
Both use the already accepted four-port private CV32E40S parity correction
and fixed per-port ACK scheduler. The C++ terminal ACK-to-RVFI-and-logger
drain remains SHA
`f4c34c187027924416f91a0995473d2733e336a1996fd299a7782d2418f76d5b`.
The zero-delay path, package image and public wrapper remain unchanged.

Twelve focused pure controls passed, including exact source hashes, terminal
monitor selection and mutation negatives. Each real fixed profile still
requires its own bounded compile/run and full accepted bus, RVFI, read,
Sail and final RAM replay review. This source control alone qualifies neither
profile and does not close T07/P1-C.
