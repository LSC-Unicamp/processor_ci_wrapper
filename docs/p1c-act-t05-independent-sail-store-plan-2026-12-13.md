# Pinned Sail store plan for ACT SB and SH

The new `p1c_act_t05_sail_store_plan.py` parses two saved traces from the
independent Sail RISC-V executable. Each trace was generated from the final
ACT ELF with the pinned ACT `sail.json` using `--trace --trace-output`;
neither uses Wrapper RTL. The compact plan and compressed raw traces are
under `tests/fixtures/`. The focused test pins Sail executable SHA-256
`b83c230eb252d31648dd805be2fc5e1ab5951c57992d7df30818b0cd8a6c6f05`,
config SHA-256 `d71237d9e72e2d56b2bf15c3e7a636d2a7b83a1b73260176b638b687e86a61d0`,
both final ELF and objdump hashes, raw trace hashes and the compact plan
hash. It verifies the final ELF load segments byte-for-byte against the
pinned ACT package before comparing saved HDL receipts. The exact per-case
source and trace hashes are in the plan fixture.

Sail emitted 402 stores for `I-sb-00` and 398 for `I-sh-00`; the CV32E40S
accepted DATA logs have 170 and 166. The difference is a real platform
boundary: Sail takes 30 trap-handler iterations and the selected CV run takes
one. The pinned objdump `trap_Mhandler` symbol locates the same eight store
instructions in each iteration. Their addresses and full-word masks agree
for the selected CV iteration, but saved trap-context payloads differ and
are **unsupported** as an independent value oracle. The comparator does
not silently copy those values from the DUT or call the whole stream exact.

Outside those handler stores, the independent Sail plan has 162 SB-case
and 158 SH-case stores. Every one matches the saved accepted DATA stream
in order, instruction PC/bits, effective address, mask and selected write
bytes. The comparison includes startup, test-body SB/SH, printer, and
terminal writes. The existing initial-image replay matches all saved final
RAM words, including preserved lanes, and actual selected signature bytes
match the independent Sail signature. Address, mask, selected data, order,
extra handler store and handler address mutations all produce a first
mismatch. Four focused pure tests passed; no HDL compile or run occurred.

This advances T05 with an independent package-derived execution plan for
all 320 non-handler accepted stores across the pair. It does not establish
an exact expected payload for the eight platform-handler stores in each
saved run, nor prescribe the handler timing from the Sail schedule. A
source-pinned CV reset/trap-context model or a separate accepted platform
oracle is required before claiming a complete 170/166-store exact-value
plan. The historical `I-sb-00` `captured_nonpass` receipt remains intact;
the corrected saved replay is reported separately. P1-C remains Open.
