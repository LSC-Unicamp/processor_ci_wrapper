# P4-B frozen-clause review for eight selected routes

This review applies the unchanged [P4-B ledger row](active-phase0-1-2-4-freeze-ledger.md)
to the owner's [eight P2-certified public selections](p2-current-tip-route-closure-2026-12-14.md).
It records only external roles, selected validation backing and concrete
machine settings. CPU internal RAM/cache organization and arbitrary startup
or clock-enable variants are outside the frozen criterion. The P4-B receipt
is an opt-in evidence projection; it is not a new neutral EffectiveJob.

| Selected route | External backing and supported setting evidence | Reset during traffic at selected generated-wrapper bytes |
| --- | --- | --- |
| PicoRV32 SV Wishbone Single | One source-checked unified endpoint, `single_shared` 32-bit base-zero harness, direct byte addresses, four select lanes and a masked same-address store/readback. The selected external byte-lane order is little; initial active-high CPU reset is held through five rising edges and the wrapper clock is direct. | The [current candidate pending-read reset](p4b-pico-selected-pending-read-reset-2026-12-14.md) cancels an unacknowledged `0x104` read, has no reset-edge ACK, then accepts a fresh address-0 fetch. This is a pending-read schedule, not all reset timings. |
| VexRiscv SV Wishbone Dual SIMULATION | Source-distinct instruction/data roles, independently backed same-address harness images and 32-bit endpoints reached by explicit 30-bit word-address left shifts. The [source-pinned role-specific map](p4b-vex-role-specific-address-clock-2026-12-14.md) uses image addresses `0x80000000` and uncached data IO `0xF0001000` with no endpoint base offset; the external sinks sample on the falling clock edge. The [current byte-store/load run](p4b-vex-selected-external-byte-order-2026-12-14.md) checks external little-endian lane 1 and an architectural `lbu` value. The initial eight-edge reset is pinned. | The [selected full-core instruction check](p4b-vex-selected-reset-traffic-2026-12-14.md) cancels a pending fetch, drains a late ACK and completes a fresh fetch. The [current data-endpoint check](p4b-vex-current-data-endpoint-reset-2026-12-14.md) cancels an RW request, drains the old ACK and completes a new component request, tied to exact selected instance wiring. The latter does not claim that the real CPU later issues a data operation. |
| AHB-Lite Single SV/VHDL | One checked unified external role and `single_shared` seeded 32-bit word at `0x1040`. A byte write from AHB address `0x1041` selects lane 1 and a same-address read returns `0x1122AA44`, establishing the selected external little-endian lane rule. The direct clock, active-low CPU reset, no-clear harness storage and pinned initial release schedules are source-backed. | Both [current-source generated candidates](p4b-ahb-lite-current-reset-requalification-2026-12-14.md) cancel a five-sample pending write with no old ACK and complete one fresh byte write. |
| AXI4-Lite Single SV/VHDL | One checked unified role and `single_shared` 32-bit byte-addressed backing at `0x1000`; masked store/readback at `0x1040` establishes the selected little-endian external lane rule. Direct clock, active-low CPU reset, no-clear harness storage and initial release schedules are pinned. | Both [current-source generated candidates](p4b-ahb-lite-current-reset-requalification-2026-12-14.md) cancel an accepted AW/W pending write with no old ACK/B, then complete one fresh read. |
| Simple one-beat AXI4 Single SV/VHDL | One checked unified role and `single_shared` four-byte backing at `0x1040`; nonuniform mask/store/readback establishes the selected external little-endian lane rule. Direct clock, active-low CPU reset, no-clear harness storage and initial release schedules are pinned. The [selected alignment guard](p4a-simple-axi4-single-alignment-guard-2026-12-14.md) rejects a live unsupported unaligned request without a WB launch and recovers for aligned traffic. | Both [guard-current generated candidates](p4b-simple-single-current-reset-requalification-2026-12-14.md) cancel a pending accepted write without old ACK/B and complete one fresh read in the same selected language route. |

## Frozen-clause disposition at the guard-current tip

1. **External role and backing:** the eight exact validation jobs have
   source-checked unified or split roles and independently exercised shared
   or separate external harness images. This does not infer CPU internal
   storage. The clause is supported at the exact selected harness boundary.
2. **Supported settings preserve transactions:** selected 32-bit width,
   address units and bases, masks, external byte-lane order, initial reset
   and direct clock are supported by the linked source and transaction
   receipts. Pico, Vex, AHB, AXI4-Lite and simple AXI4 all have finite
   current pending-request reset evidence. The Vex data result is a
   component result tied to the selected instance, while its full-core
   instruction result demonstrates restart. The eight selected routes have
   source-backed supported settings and executable transactions at their
   exact pins; this meets the frozen clause at the declared finite profile.
3. **Unsupported conversions/topology explicit:** opt-in P4-B profile IDs,
   exact selected source/candidate pins and authored machine-key guards
   reject unsupported width conversion, incompatible backing or a claimed
   different byte order before promotion. Callable omitted/default routes
   retain compatibility status without a P4-B certificate. No new explicit
   fail-open conversion/topology request is known in these eight selected
   profiles. This does not qualify unrelated callable routes.

The selected AHB, AXI4-Lite and simple AXI4 address guards reject the live
unaligned or otherwise unsupported requests identified for their exact
profiles. Vex's selected word-to-byte endpoint emits aligned byte addresses;
Pico's selected route uses direct byte addresses and the checked shared
backing. **P4-B can close for these eight declared route types under the
unchanged three clauses**, subject to coordinator review of the cited pins.
This conclusion does not certify arbitrary cores, memory capacities,
configurable endian switches, CPU internal storage, other reset schedules or
callable compatibility routes. Do not create a larger mandatory
reset/endianness matrix from this review. The frozen checklist is unchanged.
