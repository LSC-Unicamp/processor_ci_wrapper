# P2-A VexRiscv first instruction cache-line checkpoint

This bounded run extends the accepted first-fetch fixture at `454c47e`. It uses the pinned, original VexRiscv top with two independently wired `word30` endpoints and independent delayed Wishbone sinks. It does not exercise a public generated wrapper.

## Pins and scope

- Original VexRiscv source SHA-256: `465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f`; checkout HEAD `2130484fe93c04edc0f17a4991108fdef9db89b3`.
- Config SHA-256: `0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6`; saved 27-port observation SHA-256: `7b4ce264ffa7273e4cf5e9b69d9499a289cdb3dc6d6eb8f09e262c7e99599884`.
- Corrected endpoint SHA-256: `d9fab606790b222f9716f1dfbf431799cfeebe604292a9c2715199f986c01a12`; direct plan SHA-256: `fe4143ff1b2808d401d301a31ea0e5966fb276602ab290352d9e2ba2c99066fa`; `/usr/bin/verilator` SHA-256: `d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`.
- Fixture SHA-256: `17dda5fc88640389ac4851c9d0fc051e38481d4e9472fefb85788548e4d2e689`; generated `tb.sv` SHA-256: `ebe3547a56b99e2b3befbfe880c1e196f87a5af2f287ce916b5f51bf49053b12`.
- The first eight iBus beats must have word addresses `0x20000000` through `0x20000007`, byte addresses `0x80000000` through `0x8000001c`, CTI `010` for beats one through seven and `111` for beat eight, BTE `00`, SEL `f`, and no write. Each launched request must remain stable through three independent falling-edge sink samples and receive one ACK. Every first-line CPU response must contain the deterministic NOP `0x00000013` with ERR low. The later Vex `lastStageIsFiring`, `lastStagePc=0x80000000`, and `lastStageInstruction=0x00000013` mark execution after the line responses. The data endpoint remains independently wired and responsive, but data traffic is not required or inferred.

## Single tool run

Preflight showed `MemAvailable=14,889,628 KiB` and `/tmp` free space `6,803,808,256` bytes, above the 12 GiB and 4 GiB gates. The one focused command was:

```text
python -m pytest -q tests/test_p2a_vexriscv_real_first_fetch.py::test_vexriscv_pinned_cache_line --basetemp=/tmp/wrapper-p2a-vex-cache-line-run-454c47e/pytest
```

The test invoked one Verilator compile with `--binary --timing -j 1 -Wno-fatal --top-module tb`, a separate object root, the generated bench, pinned original source and endpoint. It then ran `Vtb` once, with a 180-second compile timeout, 15-second run timeout, and 500-cycle bench watchdog. The focused test passed `1/1` in 6.30 seconds. GNU Time around pytest measured 6.58 seconds wall time and 399,432 KiB peak process RSS; the temporary run root occupied 1,482,333 bytes. Syntax and `git diff --check` passed before the tool run.

The passing oracle proves the first eight checked beat identities, delayed held requests, one sink ACK per checked beat, ERR-low NOP responses, and at least one first-PC execution marker. It permits later fetches, so its final counters are lower bounds of eight rather than an assertion that the *entire run* had exactly eight requests or ACKs. The simulator stdout was captured by the test but not retained as a separate artifact; this checkpoint does not claim an independently replayable event log. It makes no data-traffic, public-renderer, general burst, physical RAM, or P2-A closure claim.
