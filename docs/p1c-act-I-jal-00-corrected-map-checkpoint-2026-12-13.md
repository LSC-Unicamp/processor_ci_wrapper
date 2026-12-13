# Mapped ACT I-jal-00 checkpoint

One serial Verilator build/run used the pinned ACT breadth manifest SHA-256
`cc2946c3dfe992c40f3da996e5c83b5e26046c7d348a81f8c57ac5ab84807e91`,
package SHA-256 `bcad4f5ca9ee7509bc5b87745dc183dd85daedc6c05c0fec50eee3c5e6a80816`,
loaded image SHA-256
`028b75084a9f804a47c18df59b60d15a4eb6a10c842148ac4a68ea4a81dab7d8`,
and exact-base printer map. The temporary top/C++ SHA-256 pins are
`4aeef3b4e63dbacb1885d5ae64db9de90807b18b43dfc1e5ac973cf51524febb`
and `9d63e0655074ae3317fafb20dc363f058f8fd26d18bd5142b6a6ba291d764eab`.
Preflight found 19,070,000 KiB available memory and 14,103,064,576 free
`/tmp` bytes. Exact argv and remaining source/tool pins are in the saved report.
Build/run exited zero in 15.836/0.084 seconds, with 347,072 KiB peak child
RSS and 183,203,914 scratch bytes.

The run reached tohost `0x000318D0 = 1` at half-cycle 34,750 and recorded
16,797 ordered RVFI retirements. Across the entire program, the independent
PC-flow decoder found 71 forward and 65 backward retired JAL, with no illegal
next-PC transition. It also recorded 116 taken-forward and 54 not-taken BEQ;
these counts include runtime code and are not a count of ACT source sites.
Six JALR retired, with three nonzero destination links checked. Exact JALR
targets remain unproved without RVFI source-register value or `pc_wdata`.

The full independent Sail signature matched all 15,128 words at
`[142448, 202960)`. Read responses among 17,196 CORE and 251 DATA ACK edges
matched the memory replay. All 68 DATA writes matched normalized RVFI stores;
14 touched final RAM words and 53 printer bytes matched. There was no invalid
address, final-state, response, signature, or PC-flow mismatch. The validator
reported runtime pass and the bounded runner reported `captured_completion`,
while retaining `qualified=false` for gate review. Independent pure replay
from the pinned package/image/Sail files and saved raw records reproduced
those comparisons and the stdout digest.

The compressed report SHA-256 is
`a4b8bdc6e37c46a12c4e646b88dd68e1b43f0fc585951728a32b9569841c8087`;
the compressed raw stdout SHA-256 is
`a81e57baaf256412e1a32b04f6cdbdd85331a4816d2bda5dd2b121c989f87fa5`
(uncompressed stdout SHA-256
`81c1a7c2175a726c20b13677215a7d40f8c110f275732151f441cb6c87643301`).
I-jalr-00 still needs its own bounded run, and exact JALR target evidence is
separate. P1-C/T06 stays Open; the frozen checklist and criteria are unchanged.
