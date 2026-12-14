# Phase 4 declared support and final-job decision — 2026-12-14

This records the owner's scope decision against the unchanged frozen P4-A,
P4-B, and P4-C clauses. It does not close a gate or change the checklist.

## P4-A and P4-B support set

The declared public support set is exactly the eight P2-certified routes in
[the current-tip P2 decision](p2-current-tip-route-closure-2026-12-14.md):
PicoRV32 SV Wishbone Single; VexRiscv SV Wishbone Dual SIMULATION; and the
exact selected AHB-Lite Single, AXI4-Lite Single, and simple one-beat AXI4
Single profiles in both SV and VHDL. Their exact profile identifiers and
limitations are in the [P4-A route matrix](p4a-eight-route-support-feasibility-2026-12-14.md).

Named AXI Dual and all other callable legacy, default, custom, overlay,
model, and unselected routes retain their documented compatibility or
unsupported status. A callable compatibility route is not an assertion of
P4 support. An explicit request to certify an excluded route must fail
closed; legacy commands may keep their existing behavior. No full AXI4,
arbitrary CPU, width-conversion, or CPU physical-memory claim follows.
The eight routes still require the P4-A protocol and P4-B machine evidence
listed in their gate reviews before either gate can close.

## P4-C comparator and new final jobs

The frozen API capture recorded argv but executed no prepared final job.
Historical final-job equality is **unavailable**, and must be reported as
such. The bounded argv comparison remains a comparison of captured command
shape only. Closure qualification must use new pinned prepared final SV and
VHDL jobs, classify every source/config/argv difference, and check VHDL
typed connections with positive and negative response traces from the same
final-job identity. The [F03x manifest review](p4c-effective-job-manifest-decision-2026-12-14.md)
records the current evidence and missing response oracle. This choice does
not assert global CFG-02 historical equality.

The frozen checklist, its acceptance clauses and gate denominator remain
unchanged. P4-A, P4-B and P4-C remain Open pending executable evidence.
