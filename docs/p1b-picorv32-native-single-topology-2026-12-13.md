# P1-B: pinned real PicoRV32 Single memory topology

This checkpoint exercises the source-provided `picorv32_wb` module through a
test-only `processorci_top` port bridge. The flat PicoRV32 config declares
`two_memory=false`, and `picorv32_wb` maps its sole `mem_*` request to one
Wishbone address, data, mask, request, and ACK port. The bridge contains no
arbiter or inferred instruction/data split. This validates a real core using
the selected 32-bit `single_shared` validation backing; it does **not**
qualify public generated-wrapper selection, other PicoRV32 adapters, or 64-bit
memory.

The selected bytes were pinned before the one Verilator 5.054 build and run:

| Input | SHA-256 |
| --- | --- |
| `RV-Bench/cores/picorv32/picorv32.v` | `0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622` |
| `RV-Bench/config/cores/picorv32.json` | `5d1ebde8a445dccafb619c42a8c10780b9bbcf96d79c13728da13091216d50d1` |
| `tests/fixtures/p1b_picorv32_native_single.sv` | `64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f` |
| `internal/memory.sv` | `eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a` |
| `internal/verification_top.sv` | `3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb` |
| `internal/soc_main.cpp` | `335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d` |
| `/usr/bin/verilator` | `d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9` |

The containing RV-Bench checkout was `218473a77b9b0baeadc6166145465ab6386afa2c`;
the core subcheckout was `87c89acc18994c8cf9a2311e871818e87d304568`.
The 66-word image SHA-256 was
`9b2774617cd2fbea5bd9f0f5022902ca964f5ad795784be5ff6f5f506f9dce69`.
It contains a pinned eight-instruction RV32I program, value 5 at byte address
`0x100`, and zero at `0x104`. The program loads 5, writes it to `0x104`,
reads it back, writes the signature at `0x3c`, writes 5 to `0xfc`, reads that
back, then loops. Both readbacks are explicit memory-state observations beyond
the signature marker.

The one focused pytest invocation passed in 5.82 seconds. Its Verilator build
took 5.724 seconds; the short simulation took 0.009 seconds. Both subprocesses
returned zero. The resource gate required at least 12 GiB available memory and
4 GiB free under `/tmp`; final scratch size was 1,728,489 bytes. The validator
reported `pass` at `runtime` with `smoke_only=true`, as expected for its generic
signature classifier. Independent response-edge monitoring passed on 245
sampled edges and 50 completed CORE requests. All 50 completions matched the
ordered `ACCEPTED_EVENT` records. The six data operations were exactly:

| Order | Direction | Address | Value | Accepted cycle |
| ---: | --- | ---: | ---: | ---: |
| 1 | read | `0x100` | 5 | 44 |
| 2 | write | `0x104` | 5 | 62 |
| 3 | read | `0x104` | 5 | 80 |
| 4 | write | `0x3c` | 5 | 98 |
| 5 | write | `0xfc` | 5 | 116 |
| 6 | read | `0xfc` | 5 | 134 |

All three writes had select `0xf`; there were no other completed writes. The
first three fetch responses were the exact first three image words at byte
addresses 0, 4 and 8. The complete raw command/trace receipt is retained at
`/tmp/p1b-pico-single-run-1213/checkpoint.json`; the runtime stdout SHA-256 is
`125619d02af85de81c6bdfa00bea7f1fe088639d2a3b5bbc117ea580f8415bfd`.

P1-B remains Open. This case supports one real 32-bit Single shared backing
profile. Public generated-wrapper topology, real Dual backing breadth,
64-bit/strict/masked variants, and configured delay/reset behavior still need
their own evidence under the original frozen criterion. No checklist or ledger
criteria changed.
