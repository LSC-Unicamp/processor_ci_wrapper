# P1-A AHB SV alternating SINGLE checkpoint

The selected SystemVerilog `ahb_to_wishbone` instance sets
`HOLD_SINGLE_REQUEST=1` and `REQUIRE_VALID_HTRANS=1`. One legal NONSEQ
SINGLE read–write–read sequence completed against an independent Wishbone
sink. The master presented the middle transfer's write data only after its
address acceptance edge and held it throughout the wait. The sink issued
ACK only after two checked stable request samples per transfer.

The focused oracle checked the ordered aligned addresses `0x1040`,
`0x1044`, `0x1048`; word mask `0xF`; direction read, write, read; write
payload `0xA1B2C3D4`; read responses `0x11223344`, `0x55667788`; and no
fourth request after two idle cycles. Its completion marker was
`P1A_AHB_SV_ALTERNATING_PASS requests=3 acks=3 reads=2 writes=1`.

Foundation commit: `32f56b1834e6b4ac9d935841b25de47aca246470`.
Selected adapter SHA-256:
`3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d`.
Focused test SHA-256:
`8907456caefba10bf36cf335199875bb545aee4638b44bebc39990aa653517fa`.
Embedded bench SHA-256:
`0624b8a36641081f6c47385ff21f807710257fc1379b221386368017ae6c8252`.
The tool was `/usr/bin/verilator`, `Verilator 5.054 2026-11-01 rev v5.054`,
binary SHA-256
`d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`.
With `T` as the fresh temporary root, the one build and one run used:

```text
/usr/bin/verilator --binary --timing -j 1 --top-module tb --Wno-fatal --Mdir T/obj T/tb.sv /tmp/wrapper-p1a-ahb-sv-parity-1213/internal/ahblite_to_wishbone.sv
T/obj/Vtb
```

The resource preflight observed `20,326,280 KiB` MemAvailable and
`14,930,317,312` free bytes in `/tmp`. The sole focused pytest passed in
4.98 s (`/usr/bin/time` elapsed 5.25 s, peak process RSS 399,472 KiB).
Python syntax and diff checks passed. No adapter RTL was changed.

This agrees with the accepted VHDL fixture's selected 32-bit SINGLE event
sequence and values. It covers one serial ordering and two-sample slave wait;
it does not establish cycle-for-cycle SV/VHDL equivalence, back-to-back
transfers without idle spacing, bursts, other widths, full reset behavior,
real-core bindings, or ISA results. P1-A remains Open under the frozen
criteria; this lane did not change the checklist or ledger.
