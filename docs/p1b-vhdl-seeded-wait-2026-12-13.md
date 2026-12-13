# P1-B VHDL seeded wait checkpoint

`internal/memory.vhd` now has a default-zero `ACK_DELAY_SEED` generic. With a
positive `ACK_DELAY_CYCLES`, seed zero retains the fixed countdown. A positive
seed chooses a wait from 1 through that bound using the same xorshift32 and
modulo rule as the selected SV responder. The state belongs to each `Memory`
instance and advances only when its pending request completes with ACK;
withdrawal cancels a request without advancing it or committing its write.
Seed with zero delay is rejected at elaboration. The immediate default path
and existing fixed-delay response logic remain selected by their old generic
values. The VHDL `natural` generic admits known nonnegative seeds through its
implementation limit; this does not claim all 32-bit SV seed values.

One focused GHDL fixture instantiated two seeded ports with bound 5 and seed
2, one fixed two-cycle port, and one unconfigured zero-delay port. The same
SV xorshift rule gives seed-2 waits of 4 then 1. Port A completed a write at
`0x40` after four cycles and read its `0x11111111` value after one. Port B
canceled a write to `0x80`, then independently reused the first four-cycle
draw and read zero at that address. The fixed port ACKed after two cycles;
the zero-delay port immediately ACKed a write and read back `0x33333333`.
The exact completion marker was
`P1B_VHDL_SEEDED_PASS A=4,1 B=cancel,4 fixed=2 zero=0 acks=2,1,1,1`.
All ports had no later unsolicited ACK.

Foundation commit: `601410330c8d462511ba074ccd9115c958358e4d`.
Selected VHDL source SHA-256:
`78665abcab877a986ff0c30c1acdc6ca575971a9e893962495bfd8910fc8003d`.
Focused test SHA-256:
`ac445d2e83e8bb8df1b076ff37b55dbe8d259cf6415cc30e4791acbf8b733718`.
Embedded bench SHA-256:
`6e8ef67075f9af479f1cf00a6046b4a3dbd04eaf5299d2a1317ba37cdde8883a`.
The tool was `/usr/bin/ghdl`, GHDL 6.0.0, binary SHA-256
`6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d`.
With `T` as the fresh temporary root, one setup and run used:

```text
/usr/bin/ghdl -a --std=08 /tmp/wrapper-p1b-vhdl-seeded-1213/internal/memory.vhd T/tb_memory_vhdl_seeded.vhd
/usr/bin/ghdl -e --std=08 tb_memory_vhdl_seeded
/usr/bin/ghdl -r --std=08 tb_memory_vhdl_seeded --assert-level=error --stop-time=150ns
```

Launch preflight observed `20,258,128 KiB` MemAvailable and
`14,885,847,040` free bytes in `/tmp`. The focused pytest passed in 0.10 s;
end-to-end elapsed time was 0.35 s, peak process RSS 59,264 KiB. GHDL
emitted two numeric_std metavalue warnings at 0 ms while the combinational
next-state signal settled before the first request edge; no unknown value
was sampled by a request. Python syntax and diff checks passed.

This is one 32-bit classic non-pipelined Wishbone responder profile. It does
not prove generated-wrapper selection, split/unified backing, masks or 64-bit
conversion, other seeds and bounds, reset cancellation, or real-core
behavior. P1-B remains Open under the frozen criteria; this lane did not edit
the checklist, ledger, or source-pin consumers.
