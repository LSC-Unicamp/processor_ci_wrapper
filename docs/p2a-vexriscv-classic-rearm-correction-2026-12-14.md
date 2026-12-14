# VexRiscv continuous classic request rearm

Foundation: accepted Wrapper `847f9c5`. The preserved [21-cycle public
trace](p2a-vexriscv-public-data-rearm-diagnostic-2026-12-14.md) shows a
CTI `000` store ACK followed immediately by a load at the same word
address while Vex CYC/STB remain high and WE changes. The earlier endpoint
stayed in `REARM` waiting for CYC/STB to fall, so no second sink request
appeared. The pinned original Vex source is still SHA-256
`465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f`.

After a sink-completed singleton response, `REARM` now accepts a new
continuous CTI `000` command only after sink ACK/ERR have dropped and a
legal CPU request differs from the completed one. It compares WE, 30-bit
word address, SEL, CTI and BTE; write data is compared when both commands
are writes. Read-data output and the read-only instruction bus's X-valued
write-data source do not create false new commands. The accepted new
fields are captured before a fresh `REQUEST`. An identical held tuple
cannot issue a duplicate request. Local invalid-control ERR has no sink
completion provenance and cannot use this path; continuing CTI `010`/`111`,
reset and drain transitions retain their prior rules.

The new independent-sink standalone bench held CYC/STB and word address
`0x3c000400` throughout one delayed store followed by a read distinguished
only by WE. It checked byte address `0xf0001000`, write data and select,
returned read data 42, then held each completed tuple for three additional
cycles. One resource-gated Verilator `-j 1` compile and short run passed:

```text
python -m pytest -q --tb=short --basetemp=/tmp/p2a-vex-classic-rearm-run-20261214/pytest tests/test_p2a_vexriscv_classic_rearm.py
1 passed in 5.06s
VEX_CLASSIC_REARM_PASS requests=2 responses=2
```

Preflight found 14,556,444 KiB MemAvailable and 6,316,044,288 bytes free
in `/tmp`. Outer elapsed time was 5.24 seconds, peak process RSS 399,756
KiB, and the isolated root occupied 925,811 bytes. Corrected endpoint
SHA-256 is
`c47db3fb7c8fbd87c5371a1cc60b868fd81b9a5de59f208a0445b9ab2ff3a540`;
the focused bench SHA-256 is
`99038d3fabc67a1a07cd2e8f410cfedeff2989bb28e8eea01ec9a55bd70d5498`.
The corrected endpoint pin was propagated to the fixed renderer, its
generated-dual and public-data fixtures in dependency order, and the
direct first-fetch fixture. The renderer SHA is now
`eb0693f2ef32a63efd0fe8fd705d5e87fa31370b1d53971a76af5b924f30cb30`;
the generated-dual test SHA is
`b3b7c07ac1b0a75dfe5e6b1e54da432d5694381fdfe03a5ac42ecfd3da5280c6`.
Five directly implicated pure renderer/public-selection checks passed.
Python syntax and staged diff checks passed. Historical checkpoint hashes
remain untouched.

This standalone check does not rerun the public Vex data roundtrip or
qualify identical back-to-back requests without an observable gap, stale
untagged sink responses, physical memory, or general Wishbone behavior.
P2-A/P2-B and the frozen checklist remain unchanged.
