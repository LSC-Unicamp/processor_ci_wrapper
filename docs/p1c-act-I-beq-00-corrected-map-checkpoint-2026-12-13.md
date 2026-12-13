# Mapped ACT I-beq-00 checkpoint

The one bounded Verilator build and run used the pinned seven-case manifest
SHA-256 `cc2946c3dfe992c40f3da996e5c83b5e26046c7d348a81f8c57ac5ab84807e91`,
ACT package SHA-256 `6a9f78552daa7747cbef1881a09d1a9adf9fa6546a0e3bee69c46f0e970e119b`,
loaded image SHA-256 `72c4749c97314f835794eebd87d757df5d248d7e1db682483ca03739e7058df9`,
and exact-base printer memory map. The temporary top and C++ SHA-256 values
are `e4391c98fb5323c19b29554572b014188009d284856091d5c5bb72d0d440bc8f`
and `56bcad6907a208dca5fb7e16992c1f42217eeab1dcd37e796db94ae4759fc409`.
Resource preflight found 19,211,204 KiB available memory and 14,118,387,712
free `/tmp` bytes. The exact argv and source/tool pins are in the report.

The build and run exited zero in 15.688 and 0.062 seconds; peak child RSS was
346,640 KiB and scratch occupied 183,204,057 bytes. The raw run reached
tohost `0x000269d0 = 1` at half-cycle 11,040. All 4,274 RVFI retirements are
ordered. The bounded PC-flow decoder observed 320 taken-forward BEQ, 16
taken-backward BEQ, 406 not-taken BEQ, and one ambiguous branch whose legal
target equals sequential PC. It also found 153 forward and 53 backward JAL,
with no illegal BEQ/JAL next-PC transition, trap or unpaired transfer. Six
JALR retired; three nonzero destination links matched. JALR target remains
unproved because this passive record lacks its source-register value and
`pc_wdata`.

The independent Sail signature comparison matched all 15,428 words at
`[96448, 158160)`, including unchanged positions. The 5,185 CORE and 1,057
DATA accepted ACK edges had matching read responses; 68 DATA writes
matched 68 normalized RVFI stores. Fourteen final touched RAM words matched
the bus replay, all 53 printer bytes were counted outside RAM, and no invalid
address or RAM-zero alias occurred. The validator reported runtime pass and
the bounded runner reported `captured_completion`; the report deliberately
keeps `qualified=false` pending independent gate review. The saved report
SHA-256 is `0e2ba026e8bcb0c84215d5060e620c1f1b41ba1c9f4fe3b5ce30ae92e8561757`;
the saved compressed stdout SHA-256 is
`ac13a2cdbe370fba22d30fddd4733d9e3e95ef1e84af187e67a3de4959808d63`
(uncompressed stdout SHA-256
`5a6510ddaa8c03fde88e53a1bbd5c858f5048f57a94afdad029d54ccf78e396a`).
An independent pure replay from the pinned package/image/signature and raw
record reproduced the full Sail, write, control-flow and stdout checks.

This is one selected real-core T06 BEQ case. I-jal-00 and I-jalr-00 still need
their own bounded runs, and exact JALR target evidence remains separate. P1-C
and T06 remain Open; the frozen checklist and criteria are unchanged.
