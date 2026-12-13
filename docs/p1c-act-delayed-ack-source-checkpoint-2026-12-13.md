# Private ACT delayed-ACK scheduler source checkpoint

This is source-only preflight for frozen T07/T08. The accepted ACT mapped
zero-delay top and all prior workload receipts remain byte-identical. The
new scheduler transforms exactly one SHA-pinned private mapped RAM block;
the production wrapper, package images, Sail references, printer address
`0x10000000` and RAM range `[0, 524288)` are unchanged.

Each CORE/DATA port captures one request and grants one ACK after its declared
wait. `fixed1`, `fixed2` and `fixed5` use one, two and five extra sampled
clock waits after capture; `seeded` uses independent pinned xorshift states
and draws 0–10 waits per captured transaction. The responder requires stable
address, direction, select and write data until ACK; withdrawal cancels the
pending request. An identical request held after ACK receives no second ACK.
Back-to-back requests with changed fields rearm without requiring CYC/STB to
drop; this is necessary because the accepted I-sw CORE trace has 1,958 pairs
of adjacent ACK edges. Identical back-to-back requests with no sampled STB
gap are indistinguishable from one held request and remain unsupported.

Every sampled request/ACK pair is emitted in the private raw log and replayed
by a pure schedule oracle before `captured_completion`. The source-only
fixed-wait control covered held requests, changed-field rearm, cancellation,
and duplicate/missing samples; pure transform checks covered the legacy top,
exact printer/memory effects and rejected unknown profiles. Two focused pure
tests and syntax/diff checks passed. No delayed HDL run has been made yet.

For the pinned I-sw package, the generated private top SHA-256 values are
`56509843ed429e5166f9a4783be902da694c14cb0b5d93cd200882e16caf0868`
for fixed1, `b41ecfbf7198bef770945b9eb5e24958740646a5fb1b56f8e5e96a0b8554c751`
for fixed2, `741cc71452d10cfa514a18abeac392bacb4c30279c639007eb979f8d1978d24a`
for fixed5, and `9e756b2561429b1f8c8bd54c4f016778c57604ad0771f37a790e7b90ad6b38be`
for seeded. The accepted zero-delay I-sw top remains
`9b92fb75e4096763e660d51fb1397e3e4e4c327e409e241047a503ab008552cb`.

The first bounded HDL checkpoint will use fixed2 on I-sw. A positive result
would cover that selected private response profile only. Seeded repeatability,
the other fixed delays, identical-field back-to-back ambiguity, public
selection, other cores/topologies, and P1-C/P1-A/P1-B closure remain open.
