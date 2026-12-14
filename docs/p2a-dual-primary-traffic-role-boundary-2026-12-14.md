# P2-A selected Dual primary traffic role boundary

The frozen P2-A clause (3) requires actual interface roles to resolve legacy
`two_memory` conflicts without inferring a physical RAM count. The existing
named AXI4-Lite and simple AXI4 Dual admissions correctly prove two distinct
CPU bus endpoints, but they cannot classify the primary endpoint as
instruction-only, data-only, or architecturally mixed. P2-A remains Open.

## Source and behavior reviewed

This review uses Wrapper commit `6e995dc`. The selected source fixtures are
`tests/test_p4a_axi4lite_public_sv_dual_write_read.py` (SHA-256
`719639e17eed5474fa73fa82b6887f229d6c3e9c84eb269ffc1f979d9ed089e8`),
`tests/test_p1a_axi4lite_public_vhdl_dual_recovery.py` (`813ca4e228354719451b01833bf1f45716e456eadd6c2151faa9789436191c9c`),
`tests/test_p4a_simple_sv_dual_public_accepted.py` (`2681249aabab9eb3e6d96636c9a712e11ec35cbc6743c7f37deceb75b81ae8e1`),
and `tests/test_p4a_simple_vhdl_dual_public_accepted.py`
(`b069b62a2cc4b959e28c7749cf1b06dee69f596ee833a2ae6103635780a5758b`).
The admission implementations are
`core/axi4lite_dual_selected_observation.py`
(`c6b54300fd9cde9e73722471f795fbd9230b22d32f01cb252a199d2b464905a3`)
and `core/simple_axi4_dual_selected_observation.py`
(`a179750040d529161280b4ce5dec006a8d076c566e877f0e98274d6d86538d4c`).

The AXI4-Lite SV selected core issues a primary write at `0x1040` and a
`DATA_` read at the same address. The VHDL recovery core issues a primary
write before reset and a primary read afterward, while `DATA_` carries a read
and a write. The simple AXI4 SV fixture derives those primary-write and
`DATA_AXI_`-read transactions from the AXI4-Lite SV fixture. The simple AXI4
VHDL fixture adds `DATA_AXI_` read and write transactions to a primary core
that already writes and reads. These tests establish channel operation and
independent adapter activity, including observed request and response counts;
none supplies an instruction-fetch identity or an architectural access class
for a primary request. A read is not necessarily an instruction fetch, and a
write does not prove that the same primary bus also fetches instructions.

The generated Single/Dual selection and adapter wiring attach the primary
CPU ports to `core_*` Wishbone outputs and the `DATA_` or `DATA_AXI_` ports to
`data_mem_*` outputs. This identifies two CPU-facing endpoints, not two RAMs.
The selected fixture configs set `interface.memory_interface='Dual'` and do
not author a `two_memory` field. Existing receipts therefore record that
legacy field as absent; for an authored Boolean they can report an endpoint
disagreement while retaining `physical_storage='unknown'`. No selected
fixture demonstrates an actual `two_memory=false` primary-role conflict.

## Decision and next evidence

Keep the primary endpoint in `other`, the `instruction` group empty, and
`physical_storage='unknown'`. Calling the primary endpoint instruction-only
from `core`, or architecturally mixed from its read/write operations, would
misstate the evidence. No source or test change is justified by this review.

The smallest role proof needs one selected CPU source whose instruction-fetch
and data-access request origins are explicit, plus an exact source-pinned
association of each origin with the observed primary and `DATA_` CPU ports.
For a core that can issue both classes on primary, a bounded accepted trace
must distinguish the two classes at the request source and show both reach
that endpoint; then record `mixed` explicitly rather than forcing an
instruction-only label. Compare that proved endpoint topology with any
authored `two_memory` value, reporting disagreement without changing it or
deriving a physical memory count. The current synthetic Dual fixtures and
generated adapter port names cannot supply this proof.
