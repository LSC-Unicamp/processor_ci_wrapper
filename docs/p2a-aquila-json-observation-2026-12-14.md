# Aquila selected-top JSON observation feasibility

Foundation: Wrapper `d3aee13`. Risk: high cross-tool evidence. Budget: one
Verilator JSON-only invocation on a private patched source copy, with no
simulator or model run. No production code, checklist, or ledger changed.
The [machine-readable receipt](p2a-aquila-json-observation-2026-12-14.json)
pins the exact 27 ordered source paths and original SHA-256 values, both
include directories, every argv element, resource preflight, private patched
top hash, output hashes, and all selected-top port locations.

The local `Aquila.json` SHA-256 was
`5cfef5d34d1811590973eb966f33e1f5f099b7c6578d31c13fa822cc2dae959e`.
The local Aquila checkout was
`2e3cdbb2f2e9b794d8eebe3278250f52ecc2acb6`. The patch SHA-256 was
`d41ea7e87650f9af56ac917e0fe3956acdcda1543126b018d721cf5c57063af9`;
the original `core_rtl/aquila_top.v` was
`b16e32aa3528c0f8d26e27ad3b1680ebb4809ad4dc5ddec3de076c4544589fbc`.
All 27 selected files were copied with `O_NOFOLLOW` into
`/tmp/p2a-aquila-json-observation-d3aee13/source`, retaining their config
order. The pinned patch applied with `patch -p1 --batch --fuzz=0` to this
copy only; the resulting top SHA-256 was
`b758c16bfcd84c9dbaddf10564e04f5fe22bed6f9ad8fb27acc47e0afd2096d2`.
No selected original file was edited.

Preflight found 15,046,426,624 bytes MemAvailable and 8,211,243,008 bytes
free in `/tmp`, above the 12 GiB and 4 GiB launch gates. The sole
`/usr/bin/verilator` 5.054 invocation used `--json-only`,
`--json-only-output`, `--json-only-meta-output`,
`--top-module aquila_top`, `-DSIMULATION`, `-Wno-fatal`, the two private
`-I` paths, and all 27 private source paths in config order. Its exact argv
is in the receipt. It returned zero in 0.09 s wall time at 23,612 KiB peak
process RSS. The private root retained 2,815,882 file bytes at receipt creation;
the exact count and raw artifact hashes are in the JSON. Verilator emitted
31 warnings, including implicit `dec_we`/`dec_re` signals and width
warnings. These warnings were retained in the hashed raw stderr and were
not interpreted as a passing functional check.

The raw JSON and meta records identify one `aquila_top` module from the
patched `core_rtl/aquila_top.v`, with three tool-resolved integer parameters:
`HART_ID=0`, `XLEN=32`, and `CLSIZE=256`. The top has 21 observed ports.
Its `M_IMEM` endpoint has a one-bit output strobe, 32-bit output address,
one-bit input done, and **256-bit input data**. Its `M_DMEM` endpoint has
one-bit output strobe and read/write bit, 32-bit output address, **256-bit
output and input data**, and one-bit input done. The separate `M_DEVICE`
endpoint and four-bit `sim_data_sel_o` are also present. The metadata maps
each port to the copied patched source and exact line (80–102 for these
ports). The top JSON includes child `RISCV_CORE0` of module `core_top` at
line 264. Thus selected hierarchy, top widths, parameter values, and source
provenance are observable with this bounded tool route.

This is **not** a role, accepted-transaction, AXI, or physical-memory proof.
The patched source suggests distinct instruction/data origins, but the JSON
does not establish first accepted request, response completion, cache-line
word selection, device routing, or a 32-bit bridge. The smallest next
implementation is a separate exact Aquila native interface profile that
pins this 27-file/patch/parameter receipt, explicitly accounts for the
256-bit IMEM/DMEM responses and `M_DEVICE` endpoint, and either implements
a checked 32-bit word selection/handshake bridge or rejects those cases.
Only then should a bounded response-aware run test one instruction and one
data acceptance/completion against independent sinks. P2-A remains Open.
