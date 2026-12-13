# Private ACT seeded wait source control

The private per-port wait scheduler retains its accepted baseline seeds
`6d2b79f5` for CORE and `9e3779b9` for DATA. An explicitly selected alternate
pair uses `31415926` and `27182818`. Each accepted grant advances the
xorshift32 state; the selected wait is the next state modulo 11, giving a
deterministic 0–10-cycle wait. The baseline seeded observed top remains SHA
`03d9e9fd7c56fa83895e08488547092498d3223a9ee2e0ef4ea07365d28912c0`;
the alternate is SHA
`88c96f9e6e7c4c01f2a798c9d7b9f39564ab54a065cd39886887089ff137b675`.
The zero-delay and fixed profiles retain their bytes. Both seeded variants
use the same pinned private OBI parity and terminal retirement control.

The pure replay selects the matching per-port seeds and rejects a wait trace
from the other seed. The receipt comparator requires the independent
validator, read, Sail, final-memory, bus/RVFI and wait-schedule oracles to
pass for each run. A same-seed repeat must match exact wait samples, all bus
edges, RVFI retirements and final state. A different seed must alter the wait
trace while retaining RVFI retirements, normalized DATA bus responses,
printer bytes and final state; CORE prefetch count is recorded separately.
The focused source/pure suite passed 15 tests. No T08 real run is inferred
from this source-only control.
