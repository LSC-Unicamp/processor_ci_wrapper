# Pinned saved T04 load and final-state oracle

This source-only checkpoint replays five immutable ACT4 CV32E40S receipts:
`I-lw-00`, `I-lb-00`, `I-lbu-00`, `I-lh-00` and `I-lhu-00`. The test pins
each compressed report and raw stdout SHA-256, the source/config/ELF and
objdump hashes in `p1c_act_t04_sail_body_plans.json`, and byte-for-byte
equality of each final ELF load segment with its pinned ACT package.
Compressed raw Sail traces are retained beside the compact plans. The
plan fixture SHA-256 is
`c40e5a8171e97aee9e6bb93a3a3081760c0ad506342f45df9839ee86fa17a3d3`.
The Sail traces were generated from those final ELFs using the pinned ACT
`sail.json` with `--trace --trace-output`. No Wrapper HDL build or run was
performed for this checkpoint.

The reference parser admits load instructions only from the source-defined
`rvtest_code_begin` through `rvtest_Mend` body. It requires a Sail memory
read and expected destination-register result for each, independently of
the Wrapper bus. The saved selected CV trace agrees in PC, instruction,
effective DATA address, mask, lane-adjusted response and retired result:

| Case | Sail test-body loads | All accepted DATA reads/RVFI loads | Sail body stores / all accepted DATA stores |
| --- | ---: | ---: | ---: |
| I-lw-00 | 249 | 316 | 63 / 71 |
| I-lb-00 | 267 | 334 | 75 / 83 |
| I-lbu-00 | 267 | 335 | 76 / 84 |
| I-lh-00 | 255 | 322 | 67 / 75 |
| I-lhu-00 | 255 | 323 | 68 / 76 |

For LB/LBU/LH/LHU, the raw `RETLOAD` records independently associate each
accepted DATA read with one nontrapping RVFI load and its unshifted RVFI
mask; the existing source-pinned decoder checks byte/halfword position and
sign or zero extension. The older LW run has no `RETLOAD` capture, so its
316 reads are paired in accepted/retired order and checked against the
decoded load width, mask and result; its source-body plan supplies direct
address/PC evidence for 249 of them. The original LB report stays
`captured_nonpass` because its then-current comparator expected an aligned
address and shifted RVFI mask. The corrected saved replay passes all 334
LB-case loads; it is recorded separately and does not rewrite that receipt.

The independent Sail body-store plan and source-decoded prior-RVFI handler
oracle also cover every accepted DATA write in these saved cases. The
initial package image plus ordered writes predicts all CORE/DATA read
responses and final touched RAM, and replays 52 or 53 case-name-dependent
printer bytes; terminal
tohost is one.
Final low-32-bit GPR records agree with the last retired destination writes
and terminal snapshot. The GPR comparison is same-run consistency, not a
separate Sail final-register oracle. Ten focused pure tests pass. Mutations
to load PC, accepted address/mask/data, retired result, read count, RVFI
mask, final RAM and terminal GPR all fail with a first mismatch.

The selected private shared-RAM fixture now has an execution-sensitive
saved oracle for these five T04 packages. Sail's different platform trap
schedule is not treated as full trace equality. Public per-case wiring,
other declared profiles and any unsupported crossing load remain open;
the frozen P1-C checklist and historical receipts are unchanged.
