# P4-B closure for eight selected public routes

The unchanged [P4-B freeze-ledger clauses](active-phase0-1-2-4-freeze-ledger.md)
are met for the owner's [eight exact P2-certified route types](p4-declared-support-decision-2026-12-14.md).
The [eight-route clause review](p4b-eight-route-frozen-clause-review-2026-12-14.md)
ties each selected source and candidate to external unified or split backing,
32-bit address and mask behavior, a checked external little-endian lane rule,
clock/reset wiring, one pinned startup schedule and a pending-request reset
case. Pico and Vex use their real selected cores; the six named AHB/AXI Single
profiles use source-checked synthetic cores and independent backing sinks.

For clause 1, the selected Single jobs check shared backing with masked
write/readback, while Vex checks distinct same-address instruction/data
images. CPU internal RAM or cache layout is outside this external-port
criterion. For clause 2, the selected machine settings and reset evidence
are itemized in the review. The [current AHB/Lite](p4b-ahb-lite-current-reset-requalification-2026-12-14.md)
and [guard-current simple AXI4](p4b-simple-single-current-reset-requalification-2026-12-14.md)
companions check cancellation and fresh progress in both languages. Pico
checks a pending read across reset; Vex checks full-core instruction restart
and current data-endpoint reset with exact selected instance wiring. The
[Vex receipt](p4b-vex-role-specific-address-clock-2026-12-14.md) records
role-specific regions and the external sink clock edge rather than inventing
one shared base. For clause 3, exact opt-in profile admission rejects
unsupported width conversion, backing and authored machine assumptions;
excluded callable routes retain compatibility or unsupported status.

The final VHDL Dual compatibility pin edit changed `main.py` bytes after
the raw simple AXI4 reset runs. A [source-only preflight follow-up](p4b-simple-reset-main-pin-followup-2026-12-14.md)
reproduced both selected candidate hashes with the new entry point and
refreshed their live test pins. The original raw execution receipts retain
their historical `main.py` hash. The source-only recheck establishes candidate
identity; the executable reset claim remains tied to the original raw runs.

This closes P4-B only for the eight finite routes and their declared machine
settings. It does not support arbitrary cores, capacities, address ranges,
endianness switches, CPU internal storage or every reset timing. The frozen
checklist, three clauses and 13-row denominator are unchanged.
