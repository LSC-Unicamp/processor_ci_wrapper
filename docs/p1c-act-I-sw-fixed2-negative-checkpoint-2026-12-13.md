# Fixed2 ACT I-sw delayed-response diagnostic

The sole authorized fixed2 run used the pinned breadth manifest SHA-256
`cc2946c3dfe992c40f3da996e5c83b5e26046c7d348a81f8c57ac5ab84807e91`
and private delayed top SHA-256
`b41ecfbf7198bef770945b9eb5e24958740646a5fb1b56f8e5e96a0b8554c751`.
Preflight found 19,119,268 KiB available memory and 14,052,999,168 free
`/tmp` bytes. The one Verilator build/run both exited zero in 15.905/2.782
seconds, at 346,476 KiB peak child RSS and 183,270,433 scratch bytes. The
case did not reach tohost one by the 2,000,000 half-cycle bound. No further
HDL run followed this failure.

The separate source-only saved-run replay reads the immutable full stdout.
All 999,995 sampled clock pairs satisfy the declared fixed2 ACK schedule:
CORE has 249,998 captures and 249,997 grants, DATA has zero captures/grants,
and there is no first schedule mismatch. The first CORE ACKs were at ticks 12
and 16, returning correct image words `0x0003b097` at address zero and
`0x0bc08093` at address four. The first architectural divergence from the
accepted zero-delay I-sw receipt is RVFI order 2: the same AUIPC instruction
at PC zero retired with `trap=1`, `rd=0`, value zero, versus zero-delay
`trap=0`, `rd=1`, value `0x0003b000`. Later accepted CORE reads alternate
addresses zero and four, with no DATA response, printer output or tohost
completion. The bounded terminal tohost snapshot is zero.

`parse_edge_records` previously required a nonempty DATA stream even when a
failed validator had none, so the original report says `capture_error` after
the validator returned `signature_missing`. The source-only parser now permits
an empty port for failed runs; the original report is unchanged. The saved
replay reports the missing DATA ACKs and first retirement divergence. Correct
ACK scheduling and read values narrow the failure to the selected
core/wrapper instruction-response path under delayed grants, but this receipt
does not prove which RTL line needs correction. T07/T08 and P1-C stay Open.

The immutable compressed report is 350,246 bytes at SHA-256
`fdf11bfa0f033661f8bf7b752ebfc2ed72bd991c9b7e7b70a67ebbbaaa07fa25`;
the full compressed raw stdout is 6,785,877 bytes at SHA-256
`027af528726e02043d11843e1d93904e3aa0f1e2f5b5146e87fe7a5bc7ebcf69`
(uncompressed SHA-256
`dfea58748ad6d3c131d7416306e0016f7d5f3138eb351b1adbd98921a7cce113`).

The ACT final ELF already embeds every Sail signature word in its loaded
image. Thus a full signature equality is nondiscriminating: this failed run
also had no Sail word mismatch despite zero DATA writes. The separate
execution-oracle audit records which accepted cases wrote selected signature
bytes and compares those writes to independent Sail values; other cases rely
on their observed ACK/RVFI/control-flow records and ACT self-check completion.
No frozen checklist or criterion changed.
