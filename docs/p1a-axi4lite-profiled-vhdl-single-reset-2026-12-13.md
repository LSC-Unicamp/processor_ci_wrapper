# P1-A profiled public VHDL AXI4-Lite Single reset checkpoint

The public generated VHDL Single wrapper selected exactly one
`DECOUPLED_WRITE_OPT_IN => true` adapter from the authored
`lite32-serial-okay-cancel-v1` profile. Seven source and fixture SHA-256
pins are in [the focused test](../tests/test_p1a_axi4lite_public_vhdl_single_reset.py).
The generated config, Processor, wrapper and bench SHA-256 values were
`d58f4bf1cce792fee03525124a4f3c0ce44c595a6a038435cde73603f26d560e`,
`45543d36aa85809aedbaa76b1f76a88207a86d4119c5c24da514972374f7c0e2`,
`68490bd1f3ad7b4a547b5799a88a18ddd5b354d3b444a165359cf409f611d193`,
and `d3078f803032918fcdbd8886d8193c57ed918148b039b4e5717d33ff255fdba6`.

One GHDL-2008 analysis, elaboration, and 225 ns run passed on the first
attempt under `--assert-level=error`. Peak process RSS by step was
7560/8896/12292 KiB; final scratch was 18608 bytes. The independent
Wishbone sink observed one old accepted AW/W write, five stable partial
write samples with select `B`, and no ACK before reset. Reset canceled that
request and the sink timer. A fresh read then had one accepted AR, three
stable full-select `F` Wishbone samples, exactly one delayed ACK and one
accepted R with `C0C0C0C0`; the core held the R response through two
READY-low checks. No stale B/R response, unsolicited request or duplicate
completion appeared. The raw local receipt is
`/tmp/p1a_axi4lite_profile_vhdl_reset_receipt.json`.

## Frozen P1-A clause review

The original row requires (1) per-port acceptance/completion, order, held
fields and no unsolicited writes; (2) mask/lane/address/width plus
consecutive, alternating and reset cases for *declared supported profiles*;
and (3) explicit unsupported variants. This checkpoint adds the public
VHDL Single cooperative reset/fresh-read path paired with the accepted
[public SV Single run](p1a-axi4lite-profiled-single-reset-2026-12-13.md).
It does not turn the direct adapter probes into public generated support.

The 32-bit classic non-pipelined monitor has a real four-event
accepted/response replay. The selected AHB NONSEQ SINGLE path has SV/VHDL
alternating delayed-ACK and selected reset evidence; INCR4 remains a
measured negative and AHB phase/width limits need the separate AHB
inventory. The selected simple AXI4 `simple32-id4-onebeat-okay-v1` path
has SV/VHDL Single pending-reset/fresh-read and selected Dual cancellation
with independent sink evidence; burst/LAST, errors, wider width and late
untagged ACK remain excluded. The finite AXI4-Lite profile now has
generated Single SV/VHDL cooperative reset/fresh-read evidence and a public
Dual SV cancellation/recovery run. Its public VHDL Dual late-ACK run stops
before a new request, so that exact generated recovery combination remains
unmeasured. The profile also excludes W-before-AW, same-role overlap,
unaligned and wider operations, errors, burst/LAST and an untagged stale ACK
after a new request.

P1-A remains **Open** pending the independent AHB profile review and
remaining declared-profile combination decisions. No frozen criterion, gate
ID, checklist or historical receipt was changed.
