# Source-pinned private OBI parity control

The fixed2 diagnostic found RVFI instruction-integrity exception cause 25
at the first non-dummy AUIPC retirement. The pinned CV32E40S package declares
`SECURE=1`; its instruction OBI checker treats grant and grant-parity equality
as an error and applies the same odd-parity rule to response-valid. The
selected wrapper tied those parity ports to zero, which agrees with a
continuously asserted grant but fails when the fixed2 responder holds grant
low. This is a concrete selected wrapper defect, separate from the private
RAM scheduler's clean sampled ACK replay.

The next run uses a disposable copy of the exact reference wrapper SHA-256
`e2e78b35e7a46cfce55f3d2a5c7d106a60ef4efe4f32a7c6e6f181fb8714b3b2`.
Only four source-bound associations change: CORE/DATA grant parity becomes
the complement of its granted ACK, and CORE/DATA response-valid parity
becomes the complement of its response-valid flop. The resulting private
wrapper SHA-256 is
`a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20`.
The same fixed2 observed top, ACT image, Sail/reference inputs and explicit
printer map remain selected. A pure reverse-diff check restores the original
bytes after undoing exactly those four replacements, and a wrong source pin
fails closed. No production wrapper or prior raw receipt changes.

One separately authorized Verilator build/run will determine whether this
parity control clears the first exception and reaches full ACT completion.
Even a positive result would be selected I-sw/fixed2 evidence only;
fixed1/fixed5, seeded waits, cancellation, other cores/topologies and P1-C
closure remain open.
