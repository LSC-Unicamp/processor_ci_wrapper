# Selected VHDL AXI4-Lite dual reset and late ACK checkpoint

This finite check uses the public generated, true-only 32-bit VHDL
AXI4-Lite dual adapter profile from Wrapper foundation `4700a9f`. The
selected adapter source is SHA-256
`5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b`.
The test pins `main.py`, `core/make_wrapper.py`, `core/bus_defines.py`, the
VHDL template, and the public dual profile fixture in its source. No
production source or frozen ledger was changed.

The test generated an exact true-only wrapper with two selected adapter
generics; its SHA-256 was
`fab7e42281ae78d639aa7f4c6b7aabdf1078d10013b075894b7572a858bdb381`.
The Processor fixture (SHA-256
`62cf45adcbf9f6c039f0acc0922d45523114dec3fe0e8206d62ed9804a6e8c5f`)
submitted one core AW/W write and one independent data AR read. The bench
(SHA-256
`59b469fd47852ba557766bc36449bd3514cbaa1818fab8792ef3ffc2cc66acdc`)
sampled both live Wishbone requests with checked role, address and core
write data/mask, then asserted reset before either sink ACKed. Reset
deasserted both WB CYC/STB pairs. The core sink emitted one late ACK after
reset, followed by one separately timed data sink late ACK. Both were
unqualified by a live request; Processor feedback asserted that no BVALID
or RVALID appeared. The Processor emitted
`PROCESSOR_DUAL_LATE_ACK_CLEAN` at 85 ns; the independent bench emitted
`DUAL_LATE_ACK_RESET_PASS core_requests=1 data_requests=1 core_late=1 data_late=1`
at 121 ns. No first mismatch occurred.

One resource-gated GHDL analysis, elaboration and bounded run passed.
The exact argv, return codes and outputs are retained in
`/tmp/p4a-vhdl-dual-late-ack-run/pytest/test_selected_dual_reset_with_0/checkpoint.json`.
The largest GHDL step peak RSS was 12,164 KiB, with 20,666 bytes of
fixture scratch. The focused pytest invocation took 0.28 s with peak
process RSS 46,600 KiB. Launch preflight observed 23,741,576 KiB
MemAvailable and 15,823,527,936 bytes free under `/tmp`.
The source-only fixture check and existing omitted/false byte-equality
control passed separately (2 tests, no HDL run).

This covers one cancellation point and two unsolicited late ACKs with
no new request after reset. It does not establish reset behavior during
every channel phase, recovery traffic, arbitrary timing, or full AXI4-Lite.
The public wrapper fixes `wb_err_i` low on both adapters, so this probe
does not claim an external error-response path. P2-B and P4-A remain Open.
