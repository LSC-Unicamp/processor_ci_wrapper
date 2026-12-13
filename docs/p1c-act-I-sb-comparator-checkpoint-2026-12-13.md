# P1-C ACT I-sb first-mismatch classification — 2026-12-13

The first mapped `I-sb-00` run used the same source-pinned ACT manifest and
Sail reference as I-sw/I-lw. Its exact command was `python
scripts/p1c_cv32e40s_act_breadth.py --bench-root
/tmp/rv-bench-p1c-act-breadth --case I-sb-00 --output
docs/p1c-act-I-sb-00-corrected-map-2026-12-13.json.gz`. The
[parsed report](p1c-act-I-sb-00-corrected-map-2026-12-13.json.gz) is 52,958
bytes, SHA-256
`7b78be18a9edd5ae4bde509c290c863d0d5e1ca60e90bdbace44562d9fd0bb8d`;
the [raw stdout](p1c-act-I-sb-00-corrected-map-2026-12-13.json.stdout.gz)
is 58,637 bytes, SHA-256
`8f75c0f2a600c1d584aed4d9f3537ccd40cafdba1c091c1ca7f3e703055dd9dc`.
The sole Verilator build/run returned zero in 15.556/0.042 seconds; outer
elapsed time was 17.08 seconds at 348,836 KiB peak RSS. The pair stopped
there and I-sh was not launched. The Wrapper simulator slot was released.

The saved runner status is `captured_nonpass` because its original comparator
compared bus store bytes directly with RVFI store fields. Its first mismatch
is write index 101 at address `0x0000BA2D`: bus mask `0x2`, data
`0x7C9CDAA0`; RVFI mask `0x1`, data `0xA07C9CDA`. The pinned LSU source
`rtl/cv32e40s_load_store_unit.sv` (SHA-256
`b9d9868cf3c6ad2dc009a43595bbd4dc315675414eb9cc273f44d84d6a83ff81`)
shifts byte enables by address lane and rotates write data by eight bits
per lane. The pinned RVFI source `bhv/cv32e40s_rvfi.sv` (SHA-256
`c5380691ee2581678afcd471af287766885e1a14ee07d230ad8cdf1752f08fa3`)
records the unshifted size mask and
pre-rotation `ex_mem_trans.wdata`. Normalizing only these two documented
representations matches **all 170** bus writes to the 170 ordered RVFI
retired writes; a byte-mask mutant fails at the same index. The original
receipt remains immutable and visibly records the comparator mismatch.

All other independent checks in the saved run were positive: tohost one at
half-cycle 4,784; 1,893 RVFI retirements; 2,213 CORE and 567 DATA ACK edges;
all read responses matched the pre-write RAM; all 15,248 Sail signature
words matched the pinned reference; final touched RAM matched masked replay;
52 exact-base printer writes had no RAM alias. This source-only review
classifies the first mismatch as **oracle representation**, not a demonstrated
DUT error. The normalized comparison has not been rerun in HDL, and split
stores crossing a word boundary still fail closed as `split_store_pairing_unproved`.
The selected I-sb result advances T05 but does not close T05 or P1-C.
