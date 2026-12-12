# Selected T02x ACK-low rearm

Foundation: `dcbb2f85928f261e9f825f836fb0fa130bfabf1d`.
The exact selected RV-Bench config remains SHA-256
`e553717e240871382696d97e238b4c92c549c46e6f04761e55da8a93cd8de843`.
The historical negative bench is retained as
`tests/fixtures/t02x_stale_ack_pre_rearm.vhd.gz` (compressed SHA-256
`8e18e704ba4187d474187206fef9fd5dd81b20e7f32d8180d71ddd9764ce9f41`,
uncompressed SHA-256 `8a61aa97c692df96c9c6850b88752a0b18c2be78013e438d46b687a084124263`).
It reproduces the pre-correction old-ACK capture at 56 ns and is deliberately
separate from current production source.

The true-only bridge now requires ACK low for both idle grant and idle request
capture, independently for instruction and data. The selected generator emits
this source; omitted and explicit-false generated wrapper bytes remain equal.
The current selected wrapper SHA-256 from direct public source-only generation
is `1928fdbc6000c1b26b7be9d1b4ff4f544416bac354064c799d6e983c29bda894`.
The public program test's source comparison checks that the four ACK-low
conditions are the only logic delta from its measured predecessor. Its old
saved VCD remains historical evidence and was not presented as a new CPU run.

One new private-root GHDL analysis, elaboration, and run passed after launch
preflight of 24,135,208,960 bytes MemAvailable and 15,785,414,656 bytes
free in `/tmp`. The source-bound fixture SHA-256 is
`d5dde9ebefd0319ca21d758b51eeedb90194dbf202b41d528d2c2f304b91afe4`.
The independent sink held both old error-free ACKs and old words through reset
release. At the first two rising edges afterward, neither grant, CYC, nor
response-valid asserted. Once both ACKs fell, the bridge granted distinct
new instruction/data addresses `0x14`/`0x40`, held both requests through a
new delayed ACK, and returned new words `0x11223344`/`0x55667788`. The pass
marker occurred at 96 ns. Analysis, elaboration, and run peak process RSS
were 7,076, 7,600, and 9,116 KiB; final scratch use was 594,070 bytes.
Exact argv and raw output are retained at
`/tmp/wrapper-t02x-rearm-positive/test_selected_rearm_positive_o0/checkpoint.json`.
The prior negative run is retained separately in the earlier checkpoint.

The focused pure run passed 34 tests with four HDL/replay cases deselected;
Python syntax and diff checks passed. One final public real CPU delayed
program then passed on exact selected wrapper SHA-256
`1928fdbc6000c1b26b7be9d1b4ff4f544416bac354064c799d6e983c29bda894`.
The validator reported a smoke-stage signature. Its separate independent
VCD oracle found no first mismatch, 32 complete instruction transactions,
and data store/load/final-store at `0x3c`, `0x3c`, and `0x40`, with ACK/valid
pairs at 755/765, 1415/1425, and 2035/2045 ns. All three GHDL calls
returned zero. The [retained VCD](../tests/fixtures/t02x_ack_low_rearm_public.vcd)
has SHA-256 `7dbb0d1f3c5c0fedabade781b67f8de1ef5913d420bd3c68a32f8df14901f9ee`.
The [receipt](p2b-t02x-ack-low-rearm-public-receipt.json) and
[raw logs](p2b-t02x-ack-low-rearm-public-logs.txt) have SHA-256
`ff9cf7e784349553dc2a0766e9df3cbb95b23b1a2538a908b886bd72f9365105`
and `a0444f634443894e0fbd368248596a00e523c85b067b9cb8182ddac97e932b3e`.
Launch preflight saw 24,134,221,824 bytes MemAvailable and 15,782,080,512
bytes free in `/tmp`; final scratch use was 209,472 bytes. This run did not
record process RSS. The signature itself is only a smoke observation;
the separate edge oracle supports the listed transaction behavior.

An old ACK pulse that arrives after ACK-low rearm and overlaps a new request
remains indistinguishable from a current ACK without a stronger sink contract
or transaction identity.
This correction does not close P2-B, protocol, ISA, or release gates; the
frozen ledger is unchanged.
