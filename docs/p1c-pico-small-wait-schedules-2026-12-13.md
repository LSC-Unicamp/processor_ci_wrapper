# Small Wrapper wait schedules — 2026-12-13

This is a selected PicoRV32 32-bit Single Wishbone candidate check for frozen
T07/T08. It uses the independent signed ALU/RAW image and terminal GPR/DATA
plan from `p1c_pico_alu_raw_qualify.py`; ACT belongs to later ProcessorCI
tests. The candidate SHA-256 is
`64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f`.
Each report pins the actual core, harness, memory, image, tool, wrapper and
effective compile/run argv. Four fresh isolated Verilator builds and five short
runs were serialized after the other Wrapper simulator lanes released the slot.
The preflight for every build required at least 12 GiB MemAvailable and 4 GiB
free `/tmp` space.

| Schedule | Report SHA-256 | Raw stdout archive SHA-256 | Accepted/completed | Build/run seconds | Peak child RSS KiB |
| --- | --- | --- | ---: | --- | ---: |
| [fixed 1](p1c-pico-waits-fixed1-2026-12-13.json) | `b80d16671f9ce19aea0c15a8aefbbf9253e5a1da17c2f78a6bf663ef135aa562` | `a4b6d49095e79e985e3fb3efbfef5a6ef22f51b357c3623f1453809461ef6183` | 59/59 | 5.452/0.005 | 346884 |
| [fixed 5](p1c-pico-waits-fixed5-2026-12-13.json) | `63c20e51af8d6c4cf92dbaaf4940cb8f400fee353ffe866f0e45d0bb838f8773` | `10cca9e76d269e39f110fbb2054d591a6f32dfddd1f63f19caa117eee0e3d31e` | 35/35 | 5.438/0.005 | 346648 |
| [seed 2](p1c-pico-waits-seed2-2026-12-13.json) | `e462a700095b16ed0c8544840a9a9abae137994ecf3799a1a50589bdc3493ece` | `ade13c57ca592a0f7fcebba4d53718df423bc1ae5c3cab5477ae45b9f4967275` | 32/32, repeated | 5.547/0.005+0.004 | 347324 |
| [seed 23](p1c-pico-waits-seed23-2026-12-13.json) | `ebe1245cf168c7d6db935d01c50868dfb8a7c9171b86dd0548217f790583c447` | `5f561d1649837cf4c9f1bc03ede1846fbbd9518d1e7165441f87ba62ef16bbfa` | 35/35 | 5.459/0.004 | 347244 |

The corresponding compressed stdout files have the same stem as each report,
with `-run2-2026-12-13.stdout.gz` appended. The seed 2 binary was run twice
without recompilation; call 2 and call 3 have the same raw SHA-256
`a87cf88a1638e92ef20bf455f64d95de03cfa1ff983bdb0d87640147f163587f`.
Seed 23 has a different trace. Its first sixteen waits are
`5,7,10,2,3,7,9,3,6,5,1,2,4,2,6,8`; seed 2 begins
`9,1,5,3,5,2,6,1,5,6,9,6,10,9,7,5`. Both encounter all waits 1–10
within the finite run. The responder's seeded rule draws 1–10, so the
accepted immediate profile supplies the zero-wait control; seeded mode itself
does not claim a zero draw. The earlier [fixed 2 receipt](p1c-small-suite-fixed2-pico-2026-12-13.md)
completes the selected T07 1/2/5 set.

For each run, the timing oracle models the exact selected fixed or xorshift32
seeded ACK edge, rejects an early ACK, and allows only one unfinished final
instruction loop fetch. The independent Wishbone edge monitor and accepted
event parser then require each counted request to complete once with held
fields. All four runs pass the same eight selected DATA effects, full-word
selects, signed SRLI/SRAI distinction, terminal x4–x16 state and completion
store. There is no first mismatch. Nine focused pure tests pass, including a
timing mutation and pinned raw replay; syntax and diff checks pass.

This qualifies the selected small candidate and its declared memory wait
profiles. It does not establish alternate cores, split topology, broader
protocol or the remaining T01/T02/T04–T06 workload cases. The old signature
is still `smoke_only`; P1-C and M1 remain Open. No frozen checklist or
production default changed.
