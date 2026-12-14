# Archived evidence checks on the current checkout

Historical evidence tests assert exact source, config, and revision pins. Their
receipts remain immutable. `tests/fixtures/archived_evidence_pins.json` names
individual archived pytest cases and the inputs they require. The collection
hook in `tests/conftest.py` skips a named case only when one of its pinned
inputs differs from the current checkout. The skip reason reports the input
and both digest prefixes.

Cases absent from the manifest still run. This includes current-route tests
for generation, validation, and protocol behavior. A matching archived pin
also leaves its case runnable. The manifest does not replace historical
receipts or change the frozen checklist.

Two pure receipt comparators use the blob from their recorded Git revision
instead of treating the present checkout as historical input. The AHB
final-job probe now compares staged candidate jobs when validation fails
before publishing a wrapper. These changes keep current-route validation
separate from saved evidence checks.
