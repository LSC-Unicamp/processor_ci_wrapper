# P1-C mapped ACT I-sh checkpoint — 2026-12-13

One selected repaired-C CV32E40S `I-sh-00` run used the corrected shared
RAM/printer map, source-pinned package/image and independent Sail reference
from the seven-case ACT manifest. The exact command was `python
scripts/p1c_cv32e40s_act_breadth.py --bench-root
/tmp/rv-bench-p1c-act-breadth --case I-sh-00 --output
docs/p1c-act-I-sh-00-corrected-map-2026-12-13.json.gz`. The
[parsed report](p1c-act-I-sh-00-corrected-map-2026-12-13.json.gz) is 51,983
bytes, SHA-256
`3f1d498a3f9041be30f9ee661b27cf378ef1f0bf45cc4e056d6476cb67151ae3`;
the [raw stdout](p1c-act-I-sh-00-corrected-map-2026-12-13.json.stdout.gz)
is 57,531 bytes, SHA-256
`857f8a9fe4b290dd4796068dac07e9dd9965e2fd3d36cc726cdaed7582a9ded4`.
The report retains exact build/run argv, input pins and output hashes. One
Verilator build and one run returned zero in 15.742 and 0.039 seconds; the
outer command took 17.20 seconds at 347,320 KiB peak RSS. The Wrapper
simulator slot was released after the run.

ACT completed with tohost one at half-cycle 4,640. There are 1,845 ordered
RVFI retirements and 2,149 CORE/543 DATA request/ACK edges. Every read
response matches the pinned image plus earlier writes at that clock edge.
All 166 DATA writes match 166 ordered RVFI retired writes after the pinned
LSU byte-lane rotation; the selected RAM writes include 97 `0x3` and two
`0xC` halfword masks. The full 15,228-word Sail signature, including
unchanged positions, matches SHA-256
`47ffbb42b101efa90d20f28d0a6cfed95228f1d6d513dac23de43ab25d1be8f3`.
The 113 final touched RAM words match independent masked replay, with no
invalid mapped address or RAM word-zero alias. The 52 exact-base printer
bytes have contiguous indices and match the ACK-edge low bytes; final
`PRINTER_COUNT` is 52.

This is one bounded real-core I-sh/T05 component. The captured halfword
stores use masks `0x3` and `0xC`; no cross-word split halfword store is
qualified by this run. Other cores, topologies and T01–T09 remain to be
checked. P1-C and the frozen checklist/criterion IDs remain unchanged.
