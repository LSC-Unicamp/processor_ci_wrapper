# P1-B SV 64-bit end boundary checkpoint — 2026-12-13

The declared synthetic 64-bit memory policy is a 4-byte-aligned sliding
window over 32-bit backing words. The frozen P1-B row asks for strict
addresses and subword/full-word state. Existing accepted checks cover
overlapping 0x40/0x44 delayed beats and a small 68-byte capacity's last beat.
This checkpoint tests the **default 4096-byte capacity** at its upper boundary
in the default zero-delay responder path. It neither changes the alignment
policy nor claims a physical backing topology or core width converter.

## Source audit and expected behavior

- `internal/memory.sv` SHA-256:
  `eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a`.
- At `0xFF4`, the 8-byte beat uses backing words 1021 and 1022. At `0xFF8`,
  the final legal beat uses words 1022 and 1023. Those beats overlap in word
  1022, which is expected under the selected sliding-window policy.
- A full write at `0xFF4`, then upper-half and low-two-byte masked writes at
  `0xFF8`, should read back `0x1122998855667788` at `0xFF4` and
  `0xAABBCCDD11229988` at `0xFF8`.
- The next word-aligned base, `0xFFC`, crosses the 4096-byte end even when
  only the lowest byte is selected. Strict whole-beat checking must reject it
  before an ACK or write.

## Verification

The focused fixture is
`tests/test_memory_64bit_end_boundary.py`; it compiles one `DATA_WIDTH=64`,
`STRICT_ADDRESS_CHECKS=1`, default `MEMORY_SIZE=4096`, default
`ACK_DELAY_CYCLES=0` instance and runs positive and negative cases from the
same executable. The test pins the production source hash before compilation.

The coordinated slot was used for one focused `python -m pytest -q
tests/test_memory_64bit_end_boundary.py` invocation: **1 passed in 4.29 s**.
The positive run matched both readbacks and completed; the negative run died
with the DUT's `out-of-range 8-byte access at 0x00000ffc` diagnostic, with no
normal completion. The command's elapsed time was 4.47 s and peak process RSS
was 349,068 KiB. Before launch, MemAvailable was 20,287,016 KiB and `/tmp`
free space was 14,929,997,824 bytes, above the 12 GiB/4 GiB gates. Python
syntax and `git diff --check` passed. No source correction is justified by
this fixture: the observed 4-byte sliding-window and whole-beat rejection
agree with the selected policy.

P1-B remains Open for seeded per-port waits, full supported width/mask matrix,
and verified split/unified physical backing topology. No frozen checklist row
or gate is changed here.
