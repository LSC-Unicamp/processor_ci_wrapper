# P1-C corrected-map ACT I-sw checkpoint — 2026-12-13

This is one source-pinned CV32E40S repaired-C ACT4 `I-sw-00` run with the
explicit private RAM/printer map. The runner used the seven-case manifest at
SHA-256 `343d94ef15d97ece6bbbe479a4e5628fbf6f9952f3f62c0e243294d099da6f03`,
the exact shared map helper at SHA-256
`86a2b6105363352b4c7831dbe0af5a7a08c008f4845d8f0b3717f77faa318806`,
and selected monitor-top SHA-256
`9b92fb75e4096763e660d51fb1397e3e4e4c327e409e241047a503ab008552cb`.
The manifest pins the package, generated image, repaired C wrapper, core,
RV-Bench checkout and Wrapper submodule. The source-only preflight passed
before the run.

The exact command was `python scripts/p1c_cv32e40s_act_breadth.py --bench-root
/tmp/rv-bench-p1c-act-breadth --case I-sw-00 --output
docs/p1c-act-I-sw-00-corrected-map-2026-12-13.json.gz`. The
[parsed report](p1c-act-I-sw-00-corrected-map-2026-12-13.json.gz) is 50,740
bytes with SHA-256
`9bb440c9eabddebbb44e0deac097a750d62ef05ba75b8a1865ac6e8957014324`;
the [raw stdout](p1c-act-I-sw-00-corrected-map-2026-12-13.json.stdout.gz)
is 56,260 bytes with SHA-256
`9b9b8401e33bc048dbb85508c8b20c5748742dc622dcfa35b89162ae9beaf664`.
The report contains exact build/run argv and output hashes. One Verilator
build and one run returned zero in 15.828 and 0.043 seconds; the outer
command took 17.33 seconds at 347,148 KiB peak RSS. The shared simulator
slot was released immediately afterward.

The ACT program completed with tohost one at half-cycle 4,576. The report
contains 1,825 ordered RVFI retirements, 2,121 CORE and 531 DATA request/ACK
edges, and 164 DATA writes matching 164 ordered RVFI retired writes. All 52
exact-base `0x10000000` writes ACKed as printer output: `PRINTER_BYTE` indices
are contiguous 0–51, the emitted bytes match the DATA ACK-edge low bytes,
and final `PRINTER_COUNT` is 52. No other out-of-RAM access was observed.
The corrected final set contains 111 changed RAM words. Replaying every
DATA write mask against the pinned initial image finds no final-word
mismatch. RAM word zero is absent from the changed set.

The earlier aliased receipt is retained separately. The corrected and old
records have identical retirements, retired writes, CORE/DATA response edges,
terminal tohost event and raw ECC register-file cells; the old receipt alone
contains extra final RAM word zero with value ten. The first difference is
therefore a private-harness backing side effect, not a changed architectural
retirement or accepted response in this finite run. The new report also
derives low 32-bit architectural GPR data from the pinned 38-bit ECC cells.

This is a bounded positive I-sw/T03 component. The ACT tohost self-check,
bus/RVFI consistency and final RAM replay do not independently supply the
frozen per-case expected event sequence or all supported workload/topology
profiles. I-lw, I-sb, I-sh, I-beq, I-jal and I-jalr have source-pinned
manifest entries but no HDL execution in this lane. P1-C remains Open, and
the frozen checklist/criterion IDs are unchanged.
