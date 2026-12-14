# P4-A closure for eight selected public routes

The unchanged [P4-A freeze-ledger clauses](active-phase0-1-2-4-freeze-ledger.md)
are met for the owner's [eight exact P2-certified route types](p4-declared-support-decision-2026-12-14.md).
The [clause-by-clause evidence review](p4a-eight-route-frozen-clause-review-2026-12-14.md)
defines the selected 32-bit widths, Single or real Vex Dual roles, eventual
cooperative sink response, independent phase/order oracles and explicit
unsupported-feature boundaries. Pico and Vex use direct Wishbone mappings;
the named AHB, AXI4-Lite and simple one-beat AXI4 Single adapters have
SV/VHDL selected executions. This closes P4-A for those finite profiles,
without certifying full AXI4, arbitrary cores, widths, stalls, old untagged
ACK identity or callable compatibility routes.

The last source-proven clause-3 leak was the simple AXI4 Single forwarding a
live unaligned request without defined lane semantics. The
[selected-only guard](p4a-simple-axi4-single-alignment-guard-2026-12-14.md)
now returns held SLVERR without Wishbone activity, clears on reset and
recovers on aligned traffic in both languages. Its two focused executable
cases and two current public P2 promotion cases passed. Current AXI4-Lite
W-first/simultaneous cases passed at selected source pins. The simple AXI4
W-first/AW-first cases passed at their recorded pre-guard source pins; the
guard source delta acts after write-channel capture and its aligned recovery
passed at the new selected pins. The selected AHB runtime exclusions and other finite
protocol receipts are cited in the evidence review.

Changing the simple adapter source also changed literal SHA pins. The
[compatibility review](p4a-simple-guard-pin-compatibility-2026-12-14.md)
requalified representative current SV/VHDL Single and VHDL Dual commands,
and refreshed the production VHDL Dual source preflight/observation pins.
SV Dual's positive fixture still fails on a read-mask expectation; the
byte-identical bench/wrapper/core run with the pre-guard adapter reproduced
the same failure. SV Dual is outside the eight certified routes. Older
pre-HDL pin failures remain historical test maintenance, and their saved
receipts were not rewritten. The generated Dual wrapper bytes remain
unchanged in the checked omitted, false and selected-true modes.

P4-B and the parent Phase 4 decision remain separate. The frozen checklist,
clauses, eight-route support set and 13-row denominator are unchanged.
