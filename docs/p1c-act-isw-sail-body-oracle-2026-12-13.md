# Independent I-sw test-body flow and store oracle

The pinned Sail 0.13.1 executable ran the pinned `I-sw-00.elf` with the
accepted ACT `sail.json` using `--trace --trace-output` and
`--test-signature`. The exact executable, ELF, config, compressed trace and
raw trace hashes are checked by the focused test. Sail's output signature
hash equals the existing ACT manifest reference hash
`a0b3768f48876bff4f42f1a3999a1a115fed061dea24f400d2f6ecf493a638ec`.
The [compressed trace](p1c-act-I-sw-sail-body-trace-2026-12-13.gz) is retained
so this comparison does not depend on a temporary file or a later model run.

The pinned ELF symbol table places `rvtest_code_begin` at `0x80` and
`rvtest_code_end` at `0x161c`. Sail and the accepted seeded-baseline-A
CV32E40S receipt have exactly **1,087** ordered instruction PCs between
those source labels, inclusive, with no trap in the selected CV body.
All **97** Sail test-body stores match the CV retired store address, full
mask and value at the same instruction, including the distinct assembly
values checked by the earlier three-store anchor. The earlier saved-case
oracle separately ties all accepted DATA writes to RVFI, reconstructs
every read response, checks final touched RAM and terminal tohost, and
keeps the old signature result labeled smoke. A changed PC, changed store
value or deleted body instruction fails with a first mismatch in the
focused pure test. One focused test passed; no new HDL run was needed.

The independent model and DUT take different platform setup and trap paths.
This oracle deliberately bounds equality to the source-labeled ACT test
body; it does not assert that their entire CORE fetch streams or platform
stores match. The 97 stores cover the I-sw body, while startup, printer and
terminal traffic retain their separate bus/RVFI/map checks. This closes the
previously missing independent I-sw test-body store plan, while other
T01–T09 case plans and the public per-case qualification remain open.

The same source-bounded body oracle also replays the six immutable
fixed1/fixed2/fixed5 and repeated/alternate seeded I-sw receipts. Each
has 1,087 matching body PCs, 97 matching body stores, a completed saved
case, and no wait-schedule mismatch. These runs retain their separate
accepted-response/final-state checks; this replay adds independent ACT
execution evidence across the T07/T08 wait profiles without another HDL
run. Seven focused pure cases passed for the body oracle and its mutation
controls.
