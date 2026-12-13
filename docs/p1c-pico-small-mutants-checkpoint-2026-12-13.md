# Small Wrapper defects missed by signature smoke — 2026-12-13

The frozen P1-C/M1 two-case clause requires two distinct wrappers that pass
the old signature smoke and then fail completed RV32I behavior. This
Wrapper-local checkpoint uses the selected 32-bit PicoRV32 Single bridge and
the small T04/T05 subword program. It does not run or depend on ACT. The
positive candidate is the accepted `64845ec8...` fixture and its directed
subword receipt has 71 paired responses, final word `0x8765ff44` at `0x100`
and `0x104`, and the expected terminal x1–x13 values. Both mutations affect
only test-only wrapper candidates; no production source or frozen checklist
was changed.

| Case | Exact candidate SHA-256 | Distinct defect | First directed mismatch | Completed wrong state |
| --- | --- | --- | --- | --- |
| `mask` | `371488eef3b8ca4dde737d7a4a6b0ae9abc3330063a4b2158caf643bf97250bf` | Drives full `core_sel=F` on every write instead of the core's byte/halfword select. | DATA event 1, byte store to `0x100`: expected select `2`, observed `F`. | Adjacent bytes are overwritten; readback and copied word become `0x87658765`, and terminal x11 is wrong. |
| `read` | `58db335b499b63629632b55abd94fcd0343b938fcdf4427e222a1ab270d59216` | Flips bit 0 of the adapter's read input only at data address `0x100`; bus response evidence remains correct. | DATA event 10, dependent full-word copy to `0x104`: expected `0x8765ff44`, observed `0x8765ff45`. | The dependent x11 and `0x104` readback are `0x8765ff45`. |

Each mutant completes the subword program with the terminal store `0x3c=5`
and exactly 71 accepted requests paired to 71 ordered responses. The mask
case's first bus divergence precedes its wrong signed byte load; the read
case's first internal load divergence is reflected by x11 and the subsequent
wrong copy write. The saved traces and positive program order support those
boundaries; there is no separate RVFI retirement capture.

The old `ADDI`→`SW` smoke was built **separately** for each exact mutant with
`internal/memory.hex` baked into `verification_top.sv`. Both fresh Verilator
compiles and short runs exit zero and report `status=pass`,
`smoke_only=true`, `signature_found=true`, and `END_OF_SIM`. Each has 11
accepted requests reconciled with 11 responses and a passing Wishbone monitor.
The signed subword program was built in separate roots, and both fresh
compile/run pairs also exit zero. The directed validator rejects each at its
own first mismatch despite the shared terminal signature value.

An initial attempt to rerun each directed binary with a different runtime
`+MEMORY_HEX` argument was **invalid**: `Memory.MEMORY_FILE` is a compile-time
parameter consumed by `$readmemh`, and those two outputs were byte-identical
to their directed runs. The two small invalid-switch JSON records retain the
argv and raw digest and explicitly exclude those attempts from the old-smoke
claim. The corrected fresh smoke builds retain generated-top SHA-256 and an
exact one-occurrence check of the compiled memory path.

All four valid jobs used isolated roots and passed resource gates. Directed
compile/run wall times were 5.503/0.005 s (`mask`) and 5.438/0.005 s (`read`),
with peak child RSS 346,600/347,008 KiB. Corrected smoke compile/run times
were 5.430/0.006 s and 5.445/0.004 s, with peak child RSS 346,900/349,068
KiB. Exact source pins, effective argv, output hashes and scratch sizes are
in the immutable reports and compressed raw traces:

| Case | Directed report / raw SHA-256 | Corrected smoke report / raw SHA-256 |
| --- | --- | --- |
| `mask` | `02c60a798df21c53db11c74c1d31c0028cd7d59df8e63a16b6d253068020972a` / `ee220704983a2bc3b4a9ef8bdb28f81693da248af96e2f6ecf40366ef695431e` | `b697b4cfab02fbcfb033a58ea0e1f318d139bfdc45d125765cf75df295680d60` / `0cefc75187a8468e5ce154b57f063dd9a9ec55ddd6e6a5eed1f81ffe037b99ff` |
| `read` | `954e5148c425cbc344040e9da1b82493cd0b83322dd6472a338cc8780de4b98e` / `c8ab9ad4bd56521641edebf079a01a05a46a4d9567ce4dd5658a2836ac3cbb1c` | `452c8bfd1450853783a39425c687b29f12a03d964cec4957bf5d749c1e830ceb` / `0cefc75187a8468e5ce154b57f063dd9a9ec55ddd6e6a5eed1f81ffe037b99ff` |

One focused pure replay checks both pinned candidates, all four valid
reports/raw traces, distinct wrong terminal states, positive completed smoke
status, and excluded invalid-switch attempts. Syntax and staged diff checks
pass. This satisfies the two small selected broken-wrapper examples; broad
candidate and protocol support remain outside this fixture and P1-C closure
still requires the supervisor's full frozen-clause review.
