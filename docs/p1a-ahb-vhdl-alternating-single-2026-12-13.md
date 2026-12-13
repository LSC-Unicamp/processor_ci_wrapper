# P1-A AHB alternating SINGLE checkpoint

The selected VHDL `ahb_to_wishbone` profile with
`HOLD_SINGLE_REQUEST=true` and `REQUIRE_VALID_HTRANS=true` completed one
legal NONSEQ read–write–read sequence against an independent Wishbone sink.
The master supplied write data after the write address acceptance edge and
held it during the wait. The sink asserted ACK only after two stable request
samples for each transfer. The focused oracle checked aligned byte addresses
`0x1040`, `0x1044`, `0x1048`, word mask `0xF`, the middle write payload
`0xA1B2C3D4`, read responses `0x11223344` and `0x55667788`, and the absence
of a fourth request. Its completion marker was
`P1A_AHB_ALTERNATING_PASS requests=3 acks=3 reads=2 writes=1`.

The selected source SHA-256 was
`354213014882a0ccd4e062ef35e980a6db62b6e257eb10176914b2f04f90bebb`;
the embedded bench SHA-256 was
`6be8ca5d4856debfd789d3a5d5f62edf0a042fe5bec6c363a7be77f606de5453`;
GHDL 6.0.0 binary SHA-256 was
`6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d`.
With `T` as the fresh temporary root, the actual command shape was:

```text
/usr/bin/ghdl -a --std=08 /tmp/wrapper-p1a-ahb-1213/internal/ahblite_to_wishbone.vhd T/tb_ahb_alternating.vhd
/usr/bin/ghdl -e --std=08 tb_ahb_alternating
/usr/bin/ghdl -r --std=08 tb_ahb_alternating --assert-level=error --stop-time=200ns
```

The first focused run failed at 46 ns on the testbench's write-data check.
One diagnostic GHDL replay identified that it drove `HWDATA` and the sink's
falling sample in the same simulation delta. The bench now allows one
nanosecond for the legal data phase to settle before that sample. The
targeted rerun passed (`1 passed in 0.07 s`); no adapter source changed.
Launch preflight observed `20,420,668 KiB` MemAvailable and
`14,964,764,672` free bytes in `/tmp`. Syntax and diff checks passed.

This is one selected 32-bit AHB SINGLE ordering and held-field result. It
does not qualify burst variants, other widths, full reset behavior, real
cores, or ISA results. P1-A remains Open under its existing frozen criteria;
the checklist and ledger were not edited in this lane.
