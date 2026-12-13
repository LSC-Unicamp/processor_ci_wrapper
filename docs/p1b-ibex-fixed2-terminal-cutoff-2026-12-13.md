# Ibex fixed-2 terminal CORE request classification

This source-only follow-up analyzes the accepted raw fixed-2 run in
`/tmp/p1b-ibex-fixed2-run-1213`. It does not repeat Verilator or change the
responder, wrapper, images, or frozen P1-B criterion. The raw simulator stdout
SHA-256 is
`7b1508514afcf496db44a88b1b1dc8c248c9339749e42910d09bf03687c4c7ff`.
The original full monitor remains **fail**: CORE request at edge 596 has no
response before trace end. The generic signature result remains smoke-only.

The selected `Memory` fixed-delay contract captures at rising edge `N` and
acknowledges at `N+D`. Here `D=2` is forwarded to both private memories. The
raw CORE edges at 596 and 598 both show active, identical address `0x0c`,
select `0xf`, read direction, and ACK low. The sole `END_OF_SIM,600` marker
means edge 600 was never sampled. Therefore the first possible ACK edge for
that request is exactly the unsampled stop edge; this tail is explicitly
classified `outstanding_at_stop`, not a completed response. A later stop, a
changed request field, a missing/duplicate stop marker, or any active DATA
tail fails the classifier. The pure synthetic mutation test covers late stop
and changed field; replay of the saved raw stdout produced
`/tmp/p1b-ibex-fixed2-run-1213/terminal-cutoff-replay.json` with start 596,
last sampled 598, predicted ACK 600, and stop 600.

The earlier saved replay still proves 97 completed CORE requests and both
DATA requests had exact two-cycle delays and stable fields. DATA completion
and accepted-event counts remain 2/2, with only read `(0,5)` and full-word
write `(0x3c,5)`. No extra DATA operation is hidden by the CORE cutoff.

This resolves the cutoff's cause for the pinned finite run; it does not show
the pending CORE request actually completing. The final HDL test was not
rerun after this source-only classification change. P1-B stays Open for the
remaining supported topology, delay, width, mask, and strict-profile matrix.
