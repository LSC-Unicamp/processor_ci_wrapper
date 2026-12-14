# P4-B selected Pico pending-read reset checkpoint

The exact selected PicoRV32 SV Wishbone Single source and public wrapper
candidate were reused. Candidate SHA-256
`ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7`
and masked image SHA-256
`3151d29731ebef8e61e850f6fc3c12b2f968c5189cd1528d09256fc1a0a3d8f7`
match the accepted [current-candidate masked run](p4b-eight-route-runtime-topology-decision-2026-12-14.md).
The pinned `soc_main.cpp` is
`335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d`;
`verification_top.sv` and `memory.sv` were the current
`3b86c2f1…` and `eb742c59…` sources. Verilator was 5.054.

The focused test renders and lints the selected candidate, then compiles
the standard `single_shared` harness once with
`-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=5`. A control run locates a pending
read of `0x104` while ACK is low. The same executable is run again with
`TEST_RESET_AT_CYCLE=152` and `TEST_RESET_RISING_EDGES=2`; only those
runtime environment values change. Both runs retain the same memory image,
candidate and delayed responder. The first test invocation stopped during
Python collection on a missing comment marker, before HDL. After that
syntax correction the focused run passed; a final run with a stricter
first-post-reset acceptance assertion passed `1/1` in 5.82 seconds.

The reset run accepted the masked byte store to `0x104` at cycle 122, then
sampled the pending read at cycle 150 with `CYC=STB=1`, `ACK=0`.
Reset was low at cycles 152 and 154: neither edge accepted a BUS event or
ACK, and the second edge had no active request. No canceled `0x104` read
completed after reset. The first later accepted transfer was a fresh
instruction fetch at address 0, cycle 172; later `0x104` reads completed
at cycles 306 and 344. The independent Wishbone monitor and accepted-event
reconciliation passed, and the run reached `END_OF_SIM,600`. Control and
reset stdout SHA-256 were respectively `e341c5fd9625e916c7aca14f21cd4afd320db3815d3da87b690440c8437ec392`
and `3feb9259285af362fe1817cec7e104796b0b3dc538a85871428ed9b267d91c6e`.

This exercises selected external pending-read cancellation and fresh
post-reset progress. It does not prove a pending write, arbitrary reset
timing, memory contents retained across a write, or reset behavior for the
other seven routes. The generated wrapper and production harness are
unchanged. P4-B remains Open.
