# P1-D selected CV32E40S strict warning disposition

This is a source-only review of the accepted disposable strict compile receipt
`p1d-strict-cv-candidate-2026-12-13.json` and its complete gzip stderr. The
candidate wrapper is SHA-256
`bf17c1df5aea4ab7cb869e4a52a334470f3871ccebd4812a50017e6f3c9ecb12`;
the source-hash map, exact argv, Verilator 5.054 pin, and raw stderr SHA-256
`5e4b875ac6c1c9c4faf10a6ae83020b7d0e89494d68443d603cf602171202bb5`
are in that receipt. The candidate removed the duplicate `ENABLE_SECOND_MEMORY`
source define, and the measured compile stopped on 279 remaining warnings before
any runtime. No warning flag or production RTL changed in this review.

## Disposition of the 279 records

| Class | Count | Selected-source decision |
| --- | ---: | --- |
| `DECLFILENAME` | 8 | Exact naming waiver candidate, with the eight-file guard below. Each warning names a module actually declared at that line; the compile argv explicitly lists each file and uses no library directory lookup. This does not change elaboration behavior. |
| `TIMESCALEMOD` | 51 | Conditional exact-class waiver candidate for this pinned source set only. All 51 records refer to different selected core files. A source scan found no non-comment numeric delay, cycle-delay, time literal or `$time`/`$realtime`/`$timeformat`/`$printtimescale` use in those files. Any source/argv drift requires a fresh review. |
| `GENUNNAMED` | 9 | Conditional exact-class waiver candidate for this selected job. The nine unnamed blocks occur only in the pinned register-file wrapper, register file and bit-count ALU; none of the selected source files references a `genblkN` path. The selected bus monitor has no dependency on those generated names. A later hierarchy-based observer needs its own review. |
| `UNUSEDPARAM`, `UNUSEDSIGNAL` | 18, 121 | Do not waive as classes yet. The selected core feature profile and all 139 individual unused objects need a consumer/feature audit; a class waiver would also hide a newly disconnected datapath signal. |
| `PINCONNECTEMPTY` | 23 | Do not waive as a class yet. Twenty pins are selected-wrapper outputs, including integrity, alert, debug and fence status, and three are internal core outputs. Each requires an exact consumer/unsupported-feature decision. |
| `ASCRANGE` | 9 | Source correction or exact zero-PMP elaboration proof. All nine `[-1:0]` declarations are in `cv32e40s_pmp.sv:57-65` with selected `PMP_NUM_REGIONS=0`; the disabled generate loop alone does not prove the vector declarations harmless. |
| `IMPLICIT` | 6 | RTL fixes. At least `sys_wfe_unqual_id`, `clic_ptr_valid` and `mret_ptr_valid` feed selected control expressions; two undeclared CSR tie-offs are assigned 32-bit zero and also produce width truncation. |
| `WIDTHEXPAND`, `WIDTHTRUNC` | 17, 7 | RTL width proofs/corrections. These include CSR, register-file, alignment-buffer, LSU and interrupt-controller logic; two truncations couple to the implicit CSR nets. |
| `UNOPTFLAT` | 8 | Source/elaboration review. Circular-logic reports include the simulated clock gate, control, CSR and LSU paths; a warning class waiver could hide a real loop. |
| `COMBDLY` | 1 | Review the simulation clock gate's `always_latch` nonblocking assignment at `bhv/cv32e40s_sim_clock_gate.sv:31`; do not waive as a timing-style nuisance without checking its edge behavior. |
| `VARHIDDEN` | 1 | Review the `USER` declaration shadowing in `cv32e40s_cs_registers.sv:150`; no class waiver from one occurrence. |

The three naming/time candidates account for 68 records. The other 211 remain
unwaived. In particular, the 39 `ASCRANGE`, `IMPLICIT`, width, `UNOPTFLAT`,
`COMBDLY` and `VARHIDDEN` records cannot be suppressed as a route to strict
runtime. The 172 unused/empty-pin records still need source-specific review.

## First corrective slice: exact filename warning policy

The first executable change should add only caller flag `-Wno-DECLFILENAME`
with a nonempty `strict_warning_waivers` reason to a disposable selected-CV
strict job. Before appending that flag, reject unless the selected wrapper,
core/source hashes and complete eight-record warning inventory still match
the pinned receipt, the eight module declarations below still match their
warning names, and the compile argv explicitly lists all eight files without
module library search. The existing public strict waiver route can carry this
reviewed per-run reason. Do not change the global compatibility command or
add `-Wno-fatal`. One subsequent bounded strict compile should record the
next first diagnostic and full residual inventory; it is **not** expected to
run until the other warning classes are resolved.

| Selected file | Declared module | SHA-256 |
| --- | --- | --- |
| `bhv/cv32e40s_sim_sffs.sv` | `cv32e40s_sffs` | `f31857c389dad6a4f452da356d91875ec72340c0d84ede7f69bcd94e64aea28c` |
| `bhv/cv32e40s_sim_clock_gate.sv` | `cv32e40s_clock_gate` | `49fadd203940a955739c8b4e9d72d7b3a26f4a196efe9b8f15d46165c06222f3` |
| `bhv/cv32e40s_sim_sffr.sv` | `cv32e40s_sffr` | `318551c977bc750db78afddc8efc1c49fe812ed2b2d625b29255520ade5da17a` |
| disposable `cv32e40s.sv` | `processorci_top` | `bf17c1df5aea4ab7cb869e4a52a334470f3871ccebd4812a50017e6f3c9ecb12` |
| disposable `build/memory.sv` | `Memory` | `d7215578345bdd67e34cca4c64fc999886a8fc6342448cb56e00a5ebaabd49da` |
| disposable `internal/axi4_to_wishbone.sv` | `axi4_to_wishbone_simple` | `4fc2bf8117c14e8395cb50b487951682929d3f463fd3c9fac8900405a5e0d46a` |
| disposable `internal/axi4lite_to_wishbone.sv` | `AXI4Lite_to_Wishbone` | `0e890b1a3fa3211b8075834c4b85b132c8d59c4d680b7f471f31131ffff5522b` |
| disposable `internal/ahblite_to_wishbone.sv` | `ahb_to_wishbone` | `1ed625a66972a185f62b0150b4fbcce1cab4a44918f085580683e59a965e039d` |

## Strict profile decision

Roadmap §1D explicitly separates strict validation from compatibility needed
by problematic external cores. The selected CV32E40S revision is such a core
for this exact strict job: a corrected duplicate define still leaves 279
fatal `-Wall` records, including live implicit control nets, widths and
circular logic. There is no narrow source correction that makes its strict
runtime supportable without either broad upstream RTL work or suppressing
behavior-sensitive classes. Mark this exact external CV profile **strict
unsupported**, retain its already measured compatibility real-core directed
evidence, and use a declared synthetic or another reviewed real profile for
strict assertion/runtime proof. Do not relabel compatibility as strict or
infer all SV/VHDL profile parity from that choice. P1-D remains Open under its
original frozen clauses and gate count.

The coordinator's separate source-pinned strict PicoRV32 Single attempt also
stopped before runtime with 63 warnings: `BLKSEQ` 21, `UNUSEDSIGNAL` 19,
`GENUNNAMED` 8, test-wrapper `PINMISSING` 7, `DECLFILENAME` 6 and
`WIDTHEXPAND` 2. That result is a separate receipt, not part of this CV
inventory. It reinforces the profile decision: review the exact Pico source
and wrapper before any waiver, especially blocking assignment and width
classes. It supplies no strict real-core runtime evidence.
