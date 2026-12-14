# Simple AXI4 guard source-pin compatibility (2026-12-14)

This bounded requalification follows the default-off alignment guard in
`internal/axi4_to_wishbone.sv` (SHA-256 `c882acb3ef8e5d0188de4fc14c2272b6c3b3d315f0447317f014988e0c5d1fdc`)
and `internal/axi4_to_wishbone.vhd` (SHA-256
`138585911aab4a9e51264c3b1d563243e984f48ce4b87d37a0ff3e06a7e8c551`).
The VHDL Dual selected-source checks in `main.py` and
`core/simple_axi4_dual_selected_observation.py` had pinned the old VHDL adapter;
both now pin the exact new source. Four representative current-route tests pin
the current entry point, renderer, and adapter. Historical receipt pin maps and
the frozen checklist were not changed.

The direct Dual observation tests passed 5/5. Source and render controls passed
for SV and VHDL Single. Three selected public generated runs passed: SV Single,
VHDL Single, and VHDL Dual. Their fourth counterpart, selected SV Dual,
compiled with Verilator in 5.06 s at 399,212 KiB peak process RSS, then failed
at 20,000 time units in `tb.sv:56`: `data WB request mismatch`. The fixture
expects read `WB_SEL=0`, while the current selected adapter assigns all-one
read strobes. This result does not qualify SV Dual behavior.

The SV Dual mismatch predates the guard. An isolated control reused byte-identical
bench (`d8dceff6c2c1052c66d3f3d9ef2dce8ad6b5c221e7caba39c1bc10062487e4aa`),
generated wrapper (`a94272cb61bbd199800f024c0ed7a1b9640e3ccf8ccc4802404c562ed18c7efd`),
and core (`9fc70ff46389e988bc2d44e538da0382bda90f7a878e7e43df8eb4e8c05a935b`),
changing only the adapter to pre-guard SHA-256
`38a177241810e0a5bf231b3128834aff6315f396408e19fd1c350730c431255d`.
Its Verilator compile passed in 5.00 s at 399,352 KiB, and its run failed at
the same `tb.sv:56` and time. This control is retained at
`/tmp/p4a-dual-pre-guard-control`; the current failure receipt is at
`/tmp/pytest-of-gabcro/pytest-796/test_selected_generated_dual_o0/receipt.json`.

The SV and VHDL Dual generated wrapper bytes were identical before and after
the guard for omitted, explicit-false, and selected-true settings. Their
selected SHA-256 values are respectively
`a94272cb61bbd199800f024c0ed7a1b9640e3ccf8ccc4802404c562ed18c7efd`
and `1d4a4c869ef11613e1429c4e1bb7998a611ff95c52cb9617b47b5c08967afe4a`.
The two Dual pure negative controls still fail their historical assertions for
specific error text; a pre-guard source control produced the same generic
selected-top admission error for both mutations. The positive render portions
passed. Assertions were not relaxed.

A preliminary broader test invocation had 15 passes and 17 pre-HDL failures.
Fifteen failures reached old `main.py` or renderer hash literals, and two
reached old hashes for an imported test file changed during exploratory pin
refresh. Those exploratory changes were reverted. The four representative
current-route tests above are the only test pin refreshes kept here; immutable
saved receipts remain unchanged. This checkpoint does not close P4-A or P4-B.
