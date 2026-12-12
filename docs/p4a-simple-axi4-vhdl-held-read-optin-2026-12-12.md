# P4-A simple VHDL AXI4 held-read opt-in

The earlier pinned negative probe `664ed88` observed one held read response
whose AXI_RDATA changed from the acknowledged `0x11223344` to the slave's
released `0xDEADBEEF` while RVALID stayed high and RREADY stayed low.
The VHDL module had driven AXI_RDATA directly from live WB_RDATA.

`internal/axi4_to_wishbone.vhd` now has a default-off
`HOLD_READ_DATA_OPT_IN` generic. When enabled, it captures WB_RDATA on
the read ACK edge and drives that saved value during `WB_READ_RESP`.
The default path still drives live WB_RDATA. The edited source is pinned
at SHA-256
`37c717153d5e495ee708a3c8a570c5400ee34a9c19b9c786fdfe6047a313d28e`;
the historical source pin was
`60e104269a9ddd676cd26ffa893e865fe67bfa8d54fcdbfefb64bf67b589e8db`.

The focused test `tests/test_p4a_simple_axi4_vhdl_read_hold.py` uses one
GHDL 6 VHDL-2008 analysis and elaboration, then two short runs of the
same independent delayed-ACK sink. Both observe one read at `0x2000`, one
qualified ACK, RVALID held with RREADY low, and WB_RDATA changing from
`0x11223344` to `0xDEADBEEF` after the request drops. With the option
off, AXI_RDATA changes to `0xDEADBEEF`, reproducing the accepted negative
oracle. With the option on, AXI_RDATA remains `0x11223344` through the
held response. The focused pytest passed 1/1 on 2026-12-12; syntax and
whitespace checks passed.

This is a bounded correction for one synthetic one-beat read and one
delayed-ACK sink. It does not address the module's missing burst controls,
independent AW/W arrival, error mapping, generated-wrapper selection,
or full AXI4 protocol qualification. P4-A and P2-B remain Open.
