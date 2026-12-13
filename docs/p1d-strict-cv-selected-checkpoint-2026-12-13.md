# P1-D selected CV32E40S strict compile boundary

One resource-gated Verilator build used the accepted C overlay bytes, the
selected CV32E40S core revision and flat config, and the same five RV32I
words and memory image as the accepted SV/VHDL real-core comparison. The
[focused test](../tests/test_p1d_strict_cv_selected.py) reuses the exact
private C++ monitor bytes from that earlier comparison; moving its literal
to a shared constant did not change the monitor SHA-256. It pins the
containing RV-Bench checkout separately from the selected core/config/C
overlay hashes and hashes all selected source files before and after the
job. The [compact receipt](p1d-strict-cv-selected-2026-12-13.json) has the
exact 79-token effective compile argv, input hashes, resource gate, return
code, GNU Time measurement and first diagnostic. The complete compiler
stderr is retained as [deterministic gzip](p1d-strict-cv-stderr-2026-12-13.gz)
with raw and compressed SHA-256 in the receipt.

Strict argv retained `-DSIMULATION`, `-Wall` and the required structural
second-memory defines. It had no `--no-assert`, `--bbox-unsup`, `-Wno-*`,
`-DSYNTHESIS`, `-DSYNTH`, `-DEN_EXCEPT`, or `-DEN_RVZICSR`. Verilator exited
**1** after 0.72 s at 102,916 KiB peak process RSS; scratch was 8,007,960
bytes. The validator returned `compile_error` at `compile`; no runtime or
three-event comparison was launched. Preflight found 19,136,876 KiB
MemAvailable and 14,239,363,072 free `/tmp` bytes. The focused pytest
passed once in 0.98 s because it asserts this truthful compile boundary.

The first compiler diagnostic is `%Warning-DEFOVERRIDE` at the selected C
wrapper line 10: its `ENABLE_SECOND_MEMORY` definition duplicates the
validator's same-valued command-line define. The full stderr contains 280
warning records in 14 classes, grouped by source ownership below.

| Owner | Count | Classes and current disposition |
| --- | ---: | --- |
| Selected C wrapper | 22 | `DEFOVERRIDE` 1 is an exact duplicate macro and a narrow source-correction or individually explained waiver candidate. `DECLFILENAME` 1 and `PINCONNECTEMPTY` 20 need source review before any class waiver. |
| Selected CV32E40S core | 252 | `UNUSEDSIGNAL` 119, `TIMESCALEMOD` 51, `UNUSEDPARAM` 18, `GENUNNAMED` 9 and `DECLFILENAME` 3 may be reviewable warning policy; `WIDTHEXPAND` 17, `WIDTHTRUNC` 7, `ASCRANGE` 9, `IMPLICIT` 6, `UNOPTFLAT` 8, `COMBDLY` 1, `VARHIDDEN` 1 and `PINCONNECTEMPTY` 3 require source-specific correctness assessment. No class was waived in this run. |
| Bundled/rendered harness | 6 | `DECLFILENAME` 4 and `UNUSEDSIGNAL` 2 are local harness source or policy candidates. |
| Other sources | 0 | No warning came from an unclassified path. |

The strict build therefore remains blocked before behavior. The accepted
compatibility real-core pair cannot be relabeled strict. A blanket warning
suppression would hide possible width, range and combinational-loop defects
in both core and wrapper code; the original §1D calls for individual review.
No canonical source, wrapper, frozen checklist or ledger row was edited.
P1-D and M1 remain Open.
