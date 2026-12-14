# P4-B selected Single external byte order

This source-only correction applies to the six exact public AHB-Lite,
AXI4-Lite and simple one-beat AXI4 Single SV/VHDL profiles. It changes only
the `system_endianness` projection in their opt-in P4-B generation receipts
from `unknown` to `little`. Their selected fixture sources, generated
candidate bytes, adapters, accepted runtime results and legacy/default
generation paths are unchanged. The existing staged validators pin each
bench SHA and its measured backing result before emitting the receipt.

| Selected family | Pinned external byte-lane oracle | Result already accepted |
| --- | --- | --- |
| AHB-Lite SV/VHDL | Benches `8a520176…` / `2bdabad2…` seed `0x11223344`, write byte offset 1 through select `2`, and require `0x1122AA44` from the same-address read. | The [current public repeat](p4a-ahb-selected-one-store-public-requalification-2026-12-14.md) passed in both languages. |
| AXI4-Lite SV/VHDL | Benches `82431224…` / `8bdb7248…` seed `0x11223344`; SV select `1` writes the low byte and reads `0x112233D4`; VHDL select `C` writes the high halfword and reads `0x12343344`. | The [stateful public repeat](p4b-axi4lite-single-selected-backed-readback-2026-12-14.md) passed in both languages. |
| Simple AXI4 SV/VHDL | Benches `33067c66…` / `f7029fd4…` seed four distinct bytes, map select lane `n` to data bits `8n+7:8n`, and reassemble the read with lane 0 in the low byte. SV select `D` reads `0xA1B233D4`; VHDL select `E` reads `0x12345644`. | The [current public repeat](p2c-simple-axi4-single-stateful-requalification-2026-12-14.md) passed in both languages. |

These source-pinned, nonuniform byte results establish the **external lane
order of each selected validation machine**. They do not establish the
internal storage layout or arbitrary unselected cores. Pico's separate
selected masked run already records `little`. Vex's selected full-word
traffic does not establish a byte-lane order and remains `unknown` in this
increment. The supported endian setting is little only; a different authored
setting is rejected by the existing explicit P4-B assumption guard.

The focused receipt suite passed `13/13`; `py_compile` and `git diff --check`
passed. No HDL was rerun because the pinned fixtures and selected behavior
are unchanged. P4-B remains Open for reset during traffic and the other
supported machine behavior not yet exercised at the current selected pins.
