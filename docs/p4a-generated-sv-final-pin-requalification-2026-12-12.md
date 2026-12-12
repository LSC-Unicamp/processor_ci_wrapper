# Generated SV AXI-Lite pin requalification

Foundation `df5e89b0dfe5cce46fca0937baf18d32a07b5113`. The generated
core-only smoke, dual-memory smoke, and core-only legacy behavior fixtures
each had exactly two stale source pins. Their `main.py` pin now matches
SHA-256 `ff33a0dc6874017983ca36c899c978987bfd4e4154ad51bd947364ee312d8be5`;
their `core/make_wrapper.py` pin now matches
`60b73c7aef0254479c8f63a497cbdf5aaebd2427982d56c33c4a7feaaaf1dcc0`.
The adapter, template, and bus-definition pins matched without edits. No
production source or testbench logic changed in this slice.

Each test ran exactly once, serially, through `python -m pytest -q -s` with
its individual test node. Each used a separate `/tmp` temporary build root,
one Verilator 5.054 `--binary --timing --Wno-fatal -j 1 -DSIMULATION
--top-module tb` compile, `/usr/bin/time -f %M`, and one short run. The
tests enforce at least 12 GiB MemAvailable and 4 GiB `/tmp` free before
launch. External preflight values were at least 23,349,136 KiB MemAvailable
and 16,089,579,520 bytes `/tmp` free across the three launches.

| Fixture | Result | Peak compile RSS | Scratch files | Pytest time | Raw log SHA-256 |
| --- | --- | ---: | ---: | ---: | --- |
| Core-only smoke | Passed; `GENERATED_CORE_SMOKE_PASS` | 397,920 KiB | 800,651 bytes | 5.48 s | `336c115adb30c61f699b28b9b50026a0db6e04cb5d44e0482cf5cae5b9b3053a` |
| Dual-memory smoke | Passed; `GENERATED_DUAL_SMOKE_PASS` | 398,868 KiB | 810,989 bytes | 5.20 s | `33e5b755405877dbec39972655725800c9c1d5a9127f325d85a07daa1d57f56f` |
| Core-only legacy boundary | Passed its negative oracle | 398,580 KiB | 844,750 bytes | 5.25 s | `43b1f56b728185d22c2b016662ac4678be0c1be073d012dda51806eb2a3dbdee` |

The legacy boundary still observes AW acceptance at cycle 2, Wishbone write
launch at cycle 3 while WVALID is low, W acceptance at cycle 8, delayed ACK
at cycle 10, and BVALID at cycle 11. This requalifies the existing generated
fixture results on current source bytes; the core/dual idle smokes and the
legacy negative do not qualify general AXI4-Lite behavior or close P2-B/P4-A.
