# P1-B frozen-clause closure decision

The frozen P1-B row asks for (1) repeatable configured and seeded delays with
cancellation and one response, (2) strict invalid-address rejection and
subword/full-word state, and (3) separate or unified image choice following
verified topology. This review uses only the explicitly selected profiles
below. It does not change the frozen row, add a gate, or infer that arbitrary
generated wrappers or external memories are correct.

| Selected profile | Exact accepted evidence | P1-B claim |
| --- | --- | --- |
| Classic SV 32-bit responder | [delayed and cancellation](project-progress-checklist.md#accepted-trace-and-smoke-foundations), [seeded per-port repeatability](wishbone-edge-profile.md#seeded-sv-memory-wait-states), [byte/halfword lanes](project-progress-checklist.md#required-before-behavioral-or-protocol-pass) | Fixed/seeded ACK timing, cancellation without extra write/ACK, stable held fields and masked readback. |
| Classic VHDL 32-bit responder | [fixed](p1b-vhdl-fixed-delay-checkpoint-2026-12-13.md), [seeded independent ports and cancellation](p1b-vhdl-seeded-wait-2026-12-13.md), [byte-mask selection](p1b-vhdl-byte-mask-selected-checkpoint-2026-12-13.md) | Default-off fixed/seeded waits and selected byte/halfword/full-word state. |
| Strict-address SV/VHDL | [SV 32/64-bit alignment, range and overflow](project-progress-checklist.md#accepted-trace-and-smoke-foundations), [SV 64-bit last legal and crossing beat](p1b-sv-64bit-end-boundary-checkpoint-2026-12-13.md), [VHDL 32-bit strict](p1b-vhdl-strict-address-checkpoint-2026-12-13.md) | Invalid requests fail before ACK or write; supported 64-bit SV uses the selected 4-byte sliding-window policy. |
| Real selected SV Single | [public generated PicoRV32 masked case](p1b-picorv32-public-single-requalification-2026-12-13.md) | Source-native `picorv32_wb` associations, one image, 50/50 accepted/completed responses, masked byte write preserving upper bytes, full-word and final readbacks. |
| Real selected SV Dual | [public corrected Ibex overlay](p1b-ibex-public-corrected-dual-2026-12-13.md), [fixed-2 delay and terminal classification](p1b-ibex-fixed2-terminal-cutoff-2026-12-13.md) | Source-pinned separate CORE/DATA roles and images, distinct same-address values, one DATA read and one write; both DATA responses and 97 completed CORE responses have exact fixed-2 timing. A last CORE request remains explicitly outstanding at the finite run stop. |
| Real selected VHDL Dual | [NEORV32 split images and halfword](p1b-vhdl-selected-halfword-split-image-2026-12-13.md), [fixed/seeded waits](p1b-vhdl-selected-wait-2026-12-13.md), [explicit backing admission](p1b-vhdl-dual-separate-backing-2026-12-13.md) | Independently pinned CORE and DATA images, selected halfword mask, one-response ACK plan, fixed CORE and seeded DATA delays. |
| Synthetic Single and 64-bit Dual topology | [VHDL full-word Single](p1b-vhdl-single-backing-2026-12-13.md), [SV split 64-bit DATA](p4b-split-64bit-data-memory-2026-12-12.md), [SV width admission](p1b-sv-supported-width-admission-2026-12-13.md) | The validation harness has one selected array for Single or two separate arrays for Dual. SV DATA widths beyond reviewed 32/64, VHDL DATA widths beyond 32, and Dual shared backing are rejected or unsupported. |

**Decision: recommend Closed for P1-B's frozen responder and backing criteria
at this explicit selected-profile boundary.** Each of the three original
clauses has executable independent evidence, source pins where a real CPU is
claimed, and a fail-closed or stated unsupported boundary for unverified
width/topology conversions. Signature-only validator outcomes were not used
as the memory oracle. The first failed Ibex grant mapping, premature VHDL
signature monitor, and Pico test-oracle mismatch remain recorded separately
from their passing corrections.

This decision does **not** close P4-B's general topology and machine-parameter
gate. Arbitrary wrapper internals are not proved by a port declaration;
64-to-32 conversion, Dual shared storage without an arbiter, real VHDL Single
core association, and real 64-bit CPU storage remain unqualified. The
canonical Pico flat config also does not select the tested source-native
Wishbone top by default. A supervisor should retain these limits in the
closure note without changing P1-B's original checklist wording.
