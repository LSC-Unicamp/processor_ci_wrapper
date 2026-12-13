# Mapped ACT I-jalr-00 checkpoint

One serial Verilator build/run used the pinned ACT breadth manifest SHA-256
`cc2946c3dfe992c40f3da996e5c83b5e26046c7d348a81f8c57ac5ab84807e91`,
package SHA-256 `131f52d8df03d451c578bb5a78e57f806e80f447264203f65b97036ce3e8cc81`,
loaded image SHA-256
`1b70ecf3b8c1263c8ce1c62d3918279b78820a766275e0f73986fc40445d515c`,
and the exact-base printer map. The private top and C++ SHA-256 pins are
`51f70c9fdd40197b73cafaadea0d674b8d980a70c32642435b9dff5c8687475b`
and `344f5ddf208c9bbba317d7ad45997a8a911f4bcb32a03c77b9f2a9c259364f29`.
Preflight found 19,194,700 KiB available memory and 14,101,827,584 free
`/tmp` bytes; exact argv and source/tool pins are in the report. Build/run
exited zero in 16.045/0.048 seconds, with 346,796 KiB peak child RSS and
183,208,664 scratch bytes.

The run reached tohost `0x0001A9E0 = 1` at half-cycle 9,712 and recorded
3,733 ordered RVFI retirements. The private source-pinned RVFI extension
emitted exactly one base-register/next-PC record per retirement. Across the
entire program, 125 JALR retired: all 125 signed-immediate targets matched
both RVFI `pc_wdata` and the following retired PC; 119 nonzero destination
links matched `PC+4`. The six JALR without a link write still had their
targets checked. The PC-flow decoder also checked 5 forward/54 backward JAL
and 244 taken-forward/55 not-taken BEQ. These are dynamic entire-program
counts, including runtime instructions, not static ACT source-site counts.
No illegal PC transition, trap or unpaired transfer occurred.

The independent Sail signature matched all 15,256 words at `[48000, 109024)`.
Read responses among 4,548 CORE and 500 DATA ACK edges matched the memory
replay. All 69 DATA writes matched normalized RVFI stores; 14 touched final
RAM words and 54 printer bytes matched. No invalid address, final-state,
response, signature, or control-flow mismatch occurred. The validator reported
runtime pass and the bounded runner reported `captured_completion`, retaining
`qualified=false` for gate review. Independent pure replay from pinned
package/image/Sail files and the raw record reproduced all comparisons,
including one-to-one RVFI extra-record binding and the stdout digest.

The compressed report SHA-256 is
`97dbb84fd4a95ce5097e034ed124b131d5c5b58f30df788e296ca83da1b9a1b9`;
the compressed raw stdout SHA-256 is
`26d09bb792e3c091700bc4fe1b4ca16ccbbab03aedfc0643c0c20ac626f76072`
(uncompressed stdout SHA-256
`182c78db70a26c5e2252ad72b40e76d8af385c2770d4925eb0f22b417a3f5481`).

This is the selected real-core JALR case. The I-beq and I-jal cases have
separate accepted receipts; their combination supports a bounded T06
workload-breadth review. P1-C remains Open for the other frozen workloads and
the two completed wrong-final-state counterexamples. No checklist or
criterion changed.
