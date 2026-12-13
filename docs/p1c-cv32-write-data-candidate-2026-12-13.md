# P1-C private upper-byte write-data candidate

This source-only candidate keeps the repaired-C CV32E40S wrapper and pinned
ACT4 `I-addi-00` image. A private wrapper mutation routes the Processor's
data write output through a new wire and forces only output bits 31:24 to
zero, leaving the four byte strobes and the read path unchanged. The
candidate wrapper SHA-256 is
`a311146f9a11123c66c1be7b90dfd38fc028ec3bbf834c327ab42dc6ed01902d`.
This is a distinct write-data mechanism from the high-region read-lane
candidate; no production wrapper changed.

The old eight-word signature program stores value 5 to `0x3C`, so this
write-data mutation leaves that value unchanged by source inspection. It is
not an independently executed signature pass. In the saved repaired-C ACT
RVFI, the first full-mask store with a nonzero upper byte is order 2476,
PC `0x00003B84`, address `0x00008380`, value `0xDB25ED37`; this candidate
would emit `0x0025ED37` for that transfer. That is later than candidate 1's
first read-value difference at order 215. Whether the ACT self-check
actually produces a completed wrong tohost result remains unmeasured.

Before admission under the frozen P1-C criterion, this exact candidate needs
one ACT run that retires and stores a wrong tohost word, one independent old
signature-smoke pass, the first different RVFI retirement and accepted/
response transaction evidence against the same repaired-C reference. A
timeout or an unchanged final state rejects it. P1-C stays Open.
