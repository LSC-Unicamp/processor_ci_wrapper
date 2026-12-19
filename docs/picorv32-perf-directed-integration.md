# PicoRV32 Perf directed Wrapper integration

The selected RV-Bench hardware wrapper is retained byte for byte as
`tests/fixtures/picorv32_rvbench_hardware_wrapper.sv` (SHA-256
`094d95ed676e5989dc1d28146ecb569b14baedd1f392e6d957bb40bcf7ff0d58`).
The Discover config is the published `picorv32.json` at SHA-256
`71b671e2b0ababa573fcfc40dcabff08a7139ec567f0e9008acc76da7ed86867`;
the core checkout is `87c89acc18994c8cf9a2311e871818e87d304568`, with
`picorv32.v` SHA-256 `0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622`.
The neutral defaults select the retained masked-response program SHA-256
`3151d29731ebef8e61e850f6fc3c12b2f968c5189cd1528d09256fc1a0a3d8f7`.
They do not change the Discover config. The resolved source-list digest is
`926396509a098cdf094173e9921137da78cd8dc239085d784dbc26fcb1a60061`.

The first real oracle run stopped at the historical fixed count of 50
completions. Its raw log SHA-256 was
`d593427f74c1ba28999644363fcd5baab4c52137504670d0cab8d1fee762474e`.
Pure replay found 84 valid response and accepted events, the expected first
16 program and data events, all seven masked data events, and only repeated
fetches of the pinned self-loop instruction at address `0x20` thereafter.
This was a count mismatch between the two exact wrapper profiles; no wrapper
source was changed. The original failed run is retained at
`/home/gabcro/.cache/processorci-perf/pico-directed-validation-20261218`.

The opt-in selected-overlay oracle now checks that complete event prefix and
allows only the self-loop tail. The legacy candidate still requires exactly
50 completions. One fresh Verilator compile and its two short runtime uses
passed in `/home/gabcro/.cache/processorci-perf/pico-directed-validation-20261218-2`.
The second raw response log has the same SHA-256 as the first. The producer
retained the exact raw log, error stream, and response argv in
`docs/evidence/picorv32_perf`, then issued a separate content-addressed
directed report and reference:

- Report ID: `d3dc6d8a9bff83a8824ffd4aa5462255868e8524f8a0ff0517c71d035d9b9df7`; saved report SHA-256 `10b57fc54e173dc3f1cb917e6e51a69229f92c7164148d22169c2454279317ea`.
- Reference ID: `46ccda95e8e7e009f08303e74ac72dfb2fc6efc4d3905cf52fb9b74be9750038`; saved reference SHA-256 `b2973a417f7ae3b142165bc1bb665091928ea6d54dd5f775e07bd66d65f1a81d`.

The `perf` verifier rechecks the selected source/config/wrapper/program/tool,
neutral job identity, report/reference hashes, and retained raw Wishbone
events. One focused saved-log replay test passed, including a data mutation
that the verifier rejects. The capture validates the simulation branch and
response-aware directed program. It does not establish the hardware
Controller reset sequence, a physical board run, or other Wrapper profiles.
