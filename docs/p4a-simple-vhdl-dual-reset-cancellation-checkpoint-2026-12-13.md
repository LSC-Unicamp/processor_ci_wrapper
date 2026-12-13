# Selected VHDL Dual reset and cooperative ACK cancellation

This bounded public generated-wrapper fixture uses the authored
`simple32-id4-onebeat-okay-v1` profile and the selected VHDL Dual
`ACCEPTED_HANDSHAKE_OPT_IN` adapters. The test pins the selected source,
renderer, template, adapter and inherited fixture builder. The generated
wrapper, synthetic Processor, configuration and testbench SHA-256 values,
exact GHDL argv and process resource measurements are in three raw receipts.
The frozen checklist and 13 gate IDs were not changed.

Before the second reset, the independent CORE sink observes six stable write
request samples at address `0x1000`, mask `1011`, and data `0x11223344`.
It schedules an ACK nine sink samples after the first request; three samples
remain when reset is asserted. Independently, the DATA sink ACKs one read at
`0x2000`; the Processor has accepted its AR and held its R response for two
sampled edges with RREADY low. Reset clears the adapter request and held
response and cancels the CORE sink's pending ACK. Three post-reset idle checks
find no stale Wishbone request or ACK. A sampled Processor assertion also
requires all four AXI response-valid inputs low in that idle window. Fresh
CORE read `0x3000` and DATA write `0x4000` then complete against separate
delayed sinks, with one response each, three and four stable request samples,
one ACK per role and zero unsolicited writes.

The [first raw receipt](p4a-simple-vhdl-dual-reset-first-receipt-2026-12-13.json)
preserves one successful analysis and elaboration followed by a failed run at
61 ns. The testbench reset after five CORE samples, before the second held
DATA response edge; the Processor's pre-reset oracle rejected that schedule.
The first run's analysis/elaboration/run peak RSS was 7,592/9,140/13,052 KiB,
and scratch was 33,495 bytes. It is a failed testbench timing attempt and
supports no reset qualification.

The [second raw receipt](p4a-simple-vhdl-dual-reset-corrected-receipt-2026-12-13.json)
records the separately authorized second analysis, elaboration and run. Only
the pre-reset wait and corresponding exact expected counts changed. All three
stages passed, with `OLD_DATA_HELD` at 71 ns, fresh CORE completion at
235 ns, fresh DATA completion at 245 ns and the final pass at 291 ns. Peak
RSS was 7,568/8,848/12,404 KiB, and scratch was 33,457 bytes. That run did
not explicitly sample AXI response-valid signals low after reset.

The [response-clear raw receipt](p4a-simple-vhdl-dual-reset-response-clear-receipt-2026-12-13.json)
records a separately authorized third analysis, elaboration and run, adding
only the explicit post-reset response-valid assertion to the synthetic
Processor. It passed with `RESET_RESPONSE_CLEARED` at 115 ns and the same
final completion at 291 ns. Peak RSS was 7,636/8,924/12,812 KiB and scratch
was 33,768 bytes. The two pure source/receipt checks, Python syntax and diff
check passed. All launch resource gates exceeded 12 GiB MemAvailable and
4 GiB free in `/tmp`.

The measured cancellation depends on a cooperative sink that clears its own
pending ACK at reset. The fixture does not prove rejection of an arbitrary
late, untagged external ACK after a new request. It is one selected 32-bit
Dual schedule; broader reset, masks, alignment, fairness, burst/LAST/error
behavior, and full AXI4 support remain unqualified. P4-A stays Open.
