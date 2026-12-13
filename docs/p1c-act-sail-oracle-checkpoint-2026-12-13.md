# P1-C independent ACT signature oracle — 2026-12-13

The ACT build at `processor_ci_tests/build/act4-cv32e40s` used upstream
riscv-arch-test revision `6e8a45123f14cebfb3df151a0e7b849b4389b33b`.
The local builder (`build_act4_cv32e40s.py`, SHA-256
`106d27e1c5a95d43d87d7e3ab357f49e83f7df2077fce1fff721f59a2cfb52ec`)
wrote `dut_config/test_config.yaml` (SHA-256
`076a0eda39fddcedf667442a58011db63f5f2e863d667178bfd9438589ab8295`)
with `ref_model_exe` set to the local Sail binary, SHA-256
`b83c230eb252d31648dd805be2fc5e1ab5951c57992d7df30818b0cd8a6c6f05`.
The pinned ACT `build_plan.py` (SHA-256
`65748b0400e88da011b381c52a071e126b9b769babff5f5414220ced186cc229`)
defines the source-to-reference pipeline: test source to signature ELF, Sail
execution to `.sig`, `sig_modify.py` (SHA-256
`1427bce89a2272f41184fea8777dc2a5ba34a64e918ac26ec1d5d044afe2e39d`)
to `.results`, then final test ELF. The saved ACT summary SHA-256 is
`52d6af585b026e3fe9266b7f5b6f2425ca6557106f50bf99303a276f47526e20`.
Neither Sail signature production nor `.results` assembly uses Wrapper RTL.
`.results` is a derived representation of the same Sail signature, not an
independent second model.

The breadth manifest now pins each of the seven package/image hashes,
Sail `.sig`, derived `.results`, `.sig.log`, begin/end signature addresses,
and the producer files above. Pure preflight passed for all seven and
verified that the two reference representations contain identical 32-bit
words over exactly the logged range; in each package the end address equals
its tohost address. The updated manifest SHA-256 is
`cc2946c3dfe992c40f3da996e5c83b5e26046c7d348a81f8c57ac5ab84807e91`.

For the already saved corrected-map I-sw run, a source-only replay of all
ACKed DATA byte masks over the pinned initial image matched **all 15,220**
Sail reference words from `0x0000B5D0` up to but excluding `0x0001A3A0`, including
unchanged positions. Its observed signature SHA-256 equals the pinned Sail
`.sig` SHA-256
`a0b3768f48876bff4f42f1a3999a1a115fed061dea24f400d2f6ecf493a638ec`.
Every CORE and DATA read response also matched the pre-write word at its
sampled ACK edge; 164 DATA writes matched 164 ordered RVFI retired writes.
The focused pure test passed and independently detected a one-bit write-data
mutation as a signature mismatch and a read-data mutation as the first
response mismatch. No HDL was rerun for this oracle addition.

The saved RTL monitor recorded final contents only for RAM words reached by
accepted writes. The full signature comparison reconstructs all positions
from the pinned initial image and logged byte masks; it does not claim an
unobserved physical-memory scan or all architectural/CSR state. This is one
source-pinned I-sw/T03 final-memory check, not closure of T03, T01–T09, or
P1-C. The original frozen checklist and criterion IDs are unchanged.
