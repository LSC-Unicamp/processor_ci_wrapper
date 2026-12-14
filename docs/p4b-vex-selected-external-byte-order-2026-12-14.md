# Selected Vex Dual external byte-lane check

This feature check keeps the current public VexRiscv Wishbone Dual
SIMULATION source, config, endpoint and generated wrapper candidate exactly
unchanged. The candidate SHA-256 was
`af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`.
The accepted public bench pin
`39339a89a91eb5be0d5499372a08587cf8519e70d01c50e0c4348eb78af0abe2`
supplied its independent instruction/data sinks and split-image checks.
The feature bench changes only the uncached IO instruction sequence and
the data sink's byte-backed oracle; it does not replace the staged P2
promotion program or add a route type.

At the uncached `0xF0001000` base, the program uses `addi x2,x0,0x5a`
(`0x05a00113`), `sb x2,1(x1)` (`0x002080a3`) and `lbu x3,1(x1)`
(`0x0010c183`). The independent sink starts with word `0x11223344`,
requires the store's byte address `0xF0001000` after the selected
word-to-byte endpoint conversion, SEL `0x2` and write-data lane 1
equal to `0x5a`. It applies only the selected byte, producing
`0x11225a44`, then returns that word on the next read. The original
source's register-writeback monitor requires the LBU result `0x5a`.
The separate instruction/data image check still passes at common byte
address `0x80000000`.

One resource-gated `/usr/bin/verilator --binary --timing -j 1` compile and
one short run passed on the first attempt:

```text
python3 -m pytest -q -s tests/test_p4b_vex_selected_byte_order.py \
  --basetemp=/tmp/p4b-vex-selected-byte-order
1 passed in 6.49s
VEX_SELECTED_BYTE_ORDER_PASS i_req=11 i_ack=10 d_req=10 d_ack=10 cpu_d=10 wb=1 exec=1 stored=11225a44
```

The generated feature bench was 13,877 bytes, SHA-256
`20a44b87fe85bc55450a7aefdb9ed6301a8ba9c9ffd314ac08568947bd1bbe3a`;
its saved `run.stdout` was 4,966 bytes, SHA-256
`47526f54537a25f5ff66271f7545f5226e898b3a7f1acbc012af16d6db91e389`.
Source and tool pins were checked before and after the run. This establishes
one external little-endian byte-lane mapping through the current selected
Vex wrapper and independent memory sink. It does not establish arbitrary
subword addresses, a configurable endian switch, CPU-internal storage or
other reset schedules. Frozen P4-B clause 2 remains subject to the other
selected routes' machine evidence; the checklist and eight route types are
unchanged.
