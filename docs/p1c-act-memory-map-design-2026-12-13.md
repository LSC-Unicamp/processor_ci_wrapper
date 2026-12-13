# P1-C private ACT memory map correction — source-only design

The first I-sw receipt completed with tohost one, but 52 writes to
`0x10000000` reached the old coherent-memory array through `address[18:2]`.
The first was edge tick 1,862, write data `0x0000000A`; it changed RAM word
zero to ten. That receipt remains a diagnostic, not a T03 pass.

The pinned ACT controller source `tools/controller/rtl/controller.sv` at
submodule `e4e604b35d5c64bb0c1dde7378636465841cf9f1` has SHA-256
`d16587cb7d8d680fb743cf4ae2f96459a364ac18e4b8b0dac831286291f70469`.
Its selected shared-memory path recognizes a virtual printer **only at
`0x10000000`**. A DATA write takes the low eight data bits, appends them to a
1024-byte ring with a 32-bit count, and gets an ACK independent of RAM.
`MemoryShared` at SHA-256
`04864fefd3d2a33876aedde5ff5217bff1af8510f821c96e6bb6051a48d35397`
ACKs RAM accesses only when the full address is below `ACCESSIBLE_BYTES`.
The pinned ACT Sail configuration, SHA-256
`d71237d9e72e2d56b2bf15c3e7a636d2a7b83a1b73260176b638b687e86a61d0`,
marks the `0x10000000` region as write-only I/O. Although that reference
region spans 4 KiB, the inspected controller implements this printer only
at its exact base address; the private test map admits only that address.

`scripts/p1c_act_memory_map.py` supplies one stable transformation for the
disposable coherent ACT top. It requires the original top SHA-256
`4eac913eb71c95f40e12a9d8bada610b9a523c3d01d9a8242c8d5f8d268097e1`
and exactly one original `COHERENT_MEMORY` block; its transformed top SHA-256
is `8df88a984b64dd05feae086704a2732024ecd4d55e938d5d5cc68e7b29fce23c`.
The pinned repaired-C wrapper SHA-256
`e2e78b35e7a46cfce55f3d2a5c7d106a60ef4efe4f32a7c6e6f181fb8714b3b2`
drives `core_we = 0` at source line 289. The original coherent harness only
wrote RAM from DATA; the corrected top explicitly rejects any CORE write
instead of silently adding a new CORE store path. Both CORE and DATA RAM
reads remain coherent for addresses 0 through 524287, and DATA writes retain
the same shared state, including valid byte-lane subword traffic. The exact printer DATA write gets
an ACK and a diagnostic byte without a RAM write. Printer reads and every
other out-of-RAM access fail explicitly. Tohost is the package's in-RAM
address, with its original completion semantics.

The pure controls passed two cases: exact printer classification and masked
RAM replay without modulo alias, plus single-block/pinned-top replacement
rejection. The helper was also applied to the actual source-pinned private
top without a simulator. A pure replay of the old I-sw artifact classifies
52 printer bytes beginning with `\nRVCP-SUMMARY: TEST PASSED -` and reports
the first old-versus-corrected final RAM mismatch at address zero: observed
`0x0000000A`, expected initial `0x0003B097`. The breadth runner now imports
the exact shared helper; its selected I-sw monitor top SHA-256 is
`9b92fb75e4096763e660d51fb1397e3e4e4c327e409e241047a503ab008552cb`.
There is **no corrected HDL result yet**. Both the
breadth runner and the separate broken-wrapper lane should import this same
helper for their next selected ACT capture; earlier receipts remain labeled
with the old aliasing behavior. P1-C and the frozen checklist remain Open.
