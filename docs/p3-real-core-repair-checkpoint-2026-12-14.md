# Phase 3 direct Wishbone real-core repair checkpoint

The existing `propose-patch` and `validate-patch` CLI/MCP path now has
executable repair evidence on both pinned real-core routes in the approved
eight-route set: PicoRV32 Wishbone Single SV and VexRiscv Wishbone Dual SV.
No new real-core route or production output is added.

Each case uses the selected neutral one-source job, observed top, checked
direct binding, and private rendered wrapper. A first syntax fault yields a
saved `compile_failed` result. A subsequent proposal removes that syntax
fault but disconnects the core's ACK input; compilation succeeds and the
route's fixed behavioral oracle reports `behavior_failed`. The final proposal
reconnects the ACK on the same candidate lineage. The repaired candidate
compiles and passes its unchanged independent oracle. `inspect-trace`
retains the first behavioral failure, and `compare-candidates` links it to
the passing repair without promoting a public wrapper.

PicoRV32 uses the already pinned masked-memory program and accepted-response
monitor in `core/workflow/pico_validation.py`. VexRiscv uses the already
pinned split-image store/load oracle in
`core/vexriscv_dual_staged_validation.py`. The selected source, candidate,
program/bench, tool, and endpoint pins remain in those validators; a repair
run substitutes only its exact saved candidate digest. The two focused real
pytest cases passed separately in 24.32 and 29.24 seconds on this checkout.

These real cores use direct Wishbone wrappers, so the result validates
connection repair rather than an adapter state-machine change. It does not
establish arbitrary real-core binding, other memory backings, wider protocol
behavior, or Phase 3 closure. The frozen checklist and legacy commands remain
unchanged.
