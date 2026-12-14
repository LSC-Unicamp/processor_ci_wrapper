# Public simple AXI4 Single validated promotion

Foundation: Wrapper `100e2d7`, including the public
`selected_adapter_validate=True` dispatch and the pinned SV/VHDL
`simple_axi4_single` staged validator. This high-risk integration check
changes no production code. It uses real `main.build_wrapper`, selected-top
observation, preprocessing, rendered-binding receipts, private staged HDL
validation and atomic promotion. The test imports existing source fixture
builders as data and applies no mock, patch or replacement validator.

The two fixed public selections set `bus_type=AXI`,
`memory_interface=Single`, `accepted_handshake_opt_in=true` and
`axi4_capability_profile=simple32-id4-onebeat-okay-v1`, then request
`require_selected_p2b_binding=True` and
`selected_adapter_validate=True`. Each language runs two serial jobs in
separate roots with identical selected config and source bytes. The actual
generated SV candidate SHA-256 in both jobs is
`c642710b30227bfeb691f542cd7cc04e8b7aa10d8434015f9c8d6e78e14377ee`;
the VHDL candidate SHA-256 in both jobs is
`21f09a84a2e07b0390486bcfd4b13b4e258f9f9f9457bba59e1a0abeddddee83`.
The production validator admits only those exact source and candidate pins
and requires the existing independent-sink write/read pass marker, including
two checked VHDL WB requests and ACKs. The selected public branch does not
invoke the old signature smoke when this flag is true.

After each first promotion, the test appends one newline to the selected
source and repeats the same public call. It raises before promotion, leaves
the known-good wrapper byte-identical and leaves no private
`.wrapper-candidate-*` sibling. The second positive job in each language
uses unchanged input bytes and produces the same candidate as the first.

Resource preflight showed 13,707,198,464 bytes MemAvailable and
6,176,133,120 bytes free under `/tmp`. The one focused command was:

```text
/usr/bin/time -f 'elapsed_s=%e peak_rss_kib=%M' -o /tmp/p2c-simple-axi-public-pytest.time timeout 180 python -m pytest -q tests/test_p2c_simple_axi4_single_public_promotion.py --basetemp=/tmp/p2c-simple-axi4-single-public-20261214
```

It passed both language cases in 11.73 seconds (11.93 seconds including
process startup), with 399,580 KiB peak pytest-process RSS. The retained
`/tmp` test root used 44,885 bytes after private staged build roots were
cleaned. The [validator checkpoint](p2c-simple-axi4-single-validated-2026-12-14.md)
records the bounded per-stage argv, tool pins, RSS and independent sink
oracles from the same production validator. Python syntax and staged diff
checks passed.

This proves P2-C public promotion for **these two fixed selected fixtures**,
with one-beat error-free independent sinks. It does not certify arbitrary
simple AXI4 cores, full AXI4 bursts/LAST, other IDs, error responses or
Phase 4 behavior. The frozen checklist and ledger remain coordinator-owned;
the parent Phase 2 decision must consider AHB and AXI4-Lite separately.
