# P1-B explicit validation backing choice — 2026-12-13

The current SV verification top instantiates one `Memory` for a Single
wrapper, or two independent `Memory` arrays for a Dual wrapper. `second_memory`
is selected from `interface.memory_interface == 'Dual'`; the legacy
`two_memory` field and the CPU's two role groups do not prove physical RAM
count or sharing inside a processor.

This bounded change adds an optional Wrapper-local `validation_backing` to
`validate_wrapper_simulation` and `--validation-backing` to model-free
`--validate`:

- `single_shared` requires a 32-bit SV wrapper with one verified CORE bus and
  no DATA bus ports. The existing MainMemory is the only backing image for
  that bus; an extra DATA image is rejected.
- `dual_separate` requires verified 32-bit CORE and DATA buses and an
  explicit DATA image. The existing MainMemory and SecondMemory are separate
  arrays, even if their image paths happen to point to equal bytes.

Both choices reject wrong roles, width, language and topology before build
work. A proposed Dual shared mode rejects because two one-port Memory
instances do not share state and the current harness has no arbiter or
dual-port responder. Omitting the option preserves the prior path and CLI
behavior. This is a validation-harness backing declaration, not an inference
about a CPU's internal physical storage.

## Verification

The pure selection and CLI forwarding test passed **1 case in 0.14 s**.
It verified the exact existing Single/Dual fixture port declarations and
failed closed for wrong role/image combinations and Dual shared selection
before build. The focused real same-address control passed **1 case in
9.93 s**. It used two isolated build roots in one pytest invocation, compiling
and running the pinned Single and Dual SV wrappers once each. Both began with
CORE image `A1B2C3D4` at address `0x20`; Dual also loaded DATA image
`11223344` at that address. The independent Wishbone edge monitor saw the
Single CORE write and readback as `A1B2C3D4`, and Dual CORE/DATA reads as
`A1B2C3D4`/`11223344` respectively. Both validator results passed. The
resource preflight exceeded 12 GiB MemAvailable and 4 GiB free `/tmp`.
GNU Time measured **10.13 s total elapsed** and **348748 KiB peak process
RSS** for the focused pytest; per-build and per-run times were not separately
recorded. Python syntax and diff checks passed. The Wrapper simulator slot
was released after this run.

P1-B stays Open until real-core physical topology selection and the remaining
supported delay, mask and width cases are qualified. The frozen checklist and
13 criterion IDs are unchanged.
