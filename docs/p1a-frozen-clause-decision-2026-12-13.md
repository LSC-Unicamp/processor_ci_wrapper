# P1-A frozen-clause decision

P1-A remains **Open** against the unchanged Phase 1 §1A and frozen ledger row. Selected evidence is scoped by the actual generated core-facing profile, not the bus name.

| Path | Accepted evidence | Remaining original-clause boundary |
| --- | --- | --- |
| Classic Wishbone | Bounded 32-bit non-pipelined monitor reconciles four real accepted/response events, held fields and selected immediate/delayed/reset cases. | Pipelined and other timing or width variants are not qualified. |
| AHB-Lite | SV/VHDL direct NONSEQ SINGLE alternating read-write-read and pending reset checks; now public generated SV/VHDL NONSEQ SINGLE delayed-ACK reads with feedback correctly bound. | Public selected write-data/byte-select and reset sequence still needed. SEQ/BUSY/IDLE, burst address/data phase, wider widths, HRESP/error and broader HREADY stalls remain outside the finite profile or unmeasured. |
| AXI4-Lite | Authored `lite32-serial-okay-cancel-v1` selects SV/VHDL Single/Dual; generated Single SV/VHDL pending-write reset/fresh-read and Dual SV/VHDL cooperative cancellation/recovery pass with independent sinks. Other selected fixtures cover channel order, masks, held responses and repeated traffic. | W-before-AW, same-role overlap, unaligned/wider operations, errors, burst/LAST and old untagged ACK after a new launch are excluded. Metadata does not validate arbitrary core traffic. |
| Simple AXI4 | Authored `simple32-id4-onebeat-okay-v1` selects SV/VHDL Single/Dual. Independent sinks cover selected alternating/consecutive traffic, full read SEL after partial writes, delayed ACK, held responses, masks, Single reset/fresh-read and Dual cooperative cancellation. | Burst/LAST, errors, wider widths, other channel combinations and untagged late ACK are outside the selected subset. |
| F03x custom | Pinned grant/registered-ACK timing and selected simulation remain under the user's simulation-only disposition. | No general custom protocol or ISA result follows. |

The smallest executable blocker for the now-public AHB subset is a generated selected write with delayed independent ACK and checked write data/mask, followed by bounded reset cancellation and a fresh transfer. Direct adapter evidence cannot substitute for that generated binding. No gate ID, checklist item, historical receipt or frozen denominator changed.
