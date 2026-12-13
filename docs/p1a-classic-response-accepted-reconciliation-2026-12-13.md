# P1-A classic response and accepted-event reconciliation

The frozen P1-A clause requires per-port accepted/completed counts, ordering,
held fields and no unsolicited writes. The existing `WB_EDGE` monitor checked
response edges, but could pass a trace whose `ACCEPTED_EVENT` rows were
missing, duplicated or changed. `reconcile_accepted` now checks both records
in their emitted global order for the bounded 32-bit classic Wishbone profile.

It first applies the existing response-edge monitor, then compares each
completion with one accepted event's port, cycle, read/write direction,
address, mask and applicable data. Missing accepted evidence is `unsupported`;
malformed rows, extra or missing events, and the first changed field fail
explicitly. The original `monitor` API and its callers are unchanged.

The focused test replays the saved real Verilator classic trace in
`docs/p0a-classic-wb-directed-receipt-2026-12-13.json`, SHA-256
`d78772b5951b2a7b1d969a17195f8bc7778e3aa09f0e04eb79d24b356894a7d6`.
Its four response edges and four accepted events agree. Removing or duplicating
an event, changing write data, or adding an orphan event fails; a two-port
interleaving retains global completion order. Seven focused monitor tests,
syntax compilation and diff check passed. No HDL changed, so the saved real
trace was replayed without another simulator run.

This check does not infer a workload result or close P1-A. AHB, AXI,
AXI4-Lite and F03x custom transactions have different acceptance rules and
must keep their selected profile evidence separate. The remaining P1-A work
is exact supported-profile coverage of 32/64-bit masks, address and width,
alternating requests, reset cancellation and unsolicited writes under
independent sinks. The frozen checklist and ledger are unchanged.
