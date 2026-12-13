# Small PicoRV32 reset/restart checkpoint — 2026-12-13

**Evidence correction:** This first run did not log the initial held-reset
edges. Its later reset/restart observations remain valid, but its T01
no-pre-reset-write claim is superseded by the private guarded run in
[the matrix reset checkpoint](p1c-small-matrix-reset-guard-checkpoint-2026-12-13.md).

Phase 1 §1C T01 requires reset held, released, and reasserted with no
reset-time writes and a legal restart. The selected Wrapper-local PicoRV32
Single Wishbone six-word program now has a default-off reset-reassertion mode.
The pinned harness holds initial reset for five rising edges, releases it,
reasserts at simulation half-cycle 108 for two rising edges, then releases it
again. The original zero-base command is unchanged. ACT is not involved.

One isolated Verilator compile/run passed for candidate SHA-256
`64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f`.
The [report](p1c-pico-fetch-reset-2026-12-13.json) SHA-256 is
`571c04a00419272457bfa24efb3d2dcb3a5fe103edaafa628bf9248bb0eb3c16`;
the [raw stdout archive](p1c-pico-fetch-reset-2026-12-13.stdout.gz) SHA-256 is
`6d3bd7b32fd265f128842ffc493bd391603be6706cc6ae0bb696b64c99d25db2`.
The report pins the candidate, core, config, harness, memory, monitor and
tool bytes, effective argv, private image, and preflight. Compile/run elapsed
time was 5.461/0.005 s, peak child RSS 346,544 KiB, and scratch 1,719,320
bytes.

The independent monitor and accepted-event reconciliation passed 31/31
completed transactions over two epochs. The reset pulse appears on rising
edges 108 and 110, with no reset-time write. Each epoch fetched the exact six
program words in order, completed read `0x100=5`, write `0x104=5`, read
`0x104=5`, and completion write `0x3c=5`; after completion, only the terminal
JAL could be fetched. The terminal x1/x2/x3 snapshot was `0x100/5/5` in each
epoch. A missing reset-held edge fails the saved replay. Seven focused pure
controls, syntax and diff checks pass.

This qualifies one selected reset/restart schedule. It does not establish
arbitrary reset timing, generated wrapper mapping, or other cores. The frozen
checklist and 13 gate IDs are unchanged; P1-C stays Open pending its remaining
small directed checks and reusable matrix review.
