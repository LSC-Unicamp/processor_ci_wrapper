# I-sw seeded 0–10 wait checkpoint

Three adjacent immutable report/stdout pairs record separate private ACT
I-sw-00 compiles and runs: seeded baseline A, seeded baseline B and alternate
seed. All used the same pinned package, corrected private CV32E40S OBI
parity, exact printer map, accepted-ACK to RVFI logger drain and the
per-port 0–10-cycle scheduler. Each validator passed with one terminal
retirement marker and no timeout. Each has 163 accepted DATA writes matching
163 RVFI stores, 530 DATA responses, no wait-schedule first mismatch,
52 printer bytes, no read/Sail/final-RAM first mismatch, and 15220 compared
Sail signature words. These signatures were preloaded; the live bus, RVFI,
printer and terminal events provide the execution-sensitive evidence.

Baseline A and B have identical raw stdout SHA-256
`69e486d6de68b4cc4e890959c9ba796152ae4b64ce6e57e6626e29a5800e26b8`.
The independent receipt comparator found exact equality of wait samples,
all CORE/DATA bus edges, RVFI retirements and stores, final words and GPRs,
and printer bytes. Both have 2030 CORE and 530 DATA response edges.

The alternate seed has raw stdout SHA-256
`cefc260c3aee7704390a7d7bb8d9bf0772096e017f8a92571cfc4c8f76cf465f`.
Its wait samples differ, while RVFI retirements/stores, normalized DATA bus
responses, final words/GPRs and printer bytes match baseline exactly. It has
2038 CORE prefetch response edges and the same 530 DATA edges. Each run's
CORE read responses independently match its mapped RAM oracle; extra
prefetches are not treated as architectural differences.

The three compile times were 15.679, 15.952 and 15.927 seconds; run times
were 0.075, 0.075 and 0.074 seconds. Peak child RSS was 347196, 346980 and
346896 KiB; scratch was 183324292, 183324258 and 183324147 bytes. Each
run passed the source and resource preflight. This is a private I-sw T08
checkpoint, not seeded validation across the declared topology/workload
matrix or a public wrapper qualification. P1-C remains Open.
