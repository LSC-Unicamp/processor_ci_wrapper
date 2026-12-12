# P4-A public SV core opt-in runtime retry

This is the single corrected retry of the source-only observer revision in `tests/test_p4a_axi4lite_public_sv_core_optin_runtime.py`, based on accepted Wrapper foundation `78eb9f9`. The generated profile is one SV core-only AXI-Lite / Single adapter with `decoupled_write_opt_in: true`. Source preparation and built-in validation are patched by the test; the public `main.build_wrapper` route renders the wrapper, and the test checks one 32-bit core adapter with exactly one `.DECOUPLED_WRITE_OPT_IN (1)` before compiling it. No production or test source was changed for this retry.

## Source pins and preflight

All five SHA-256 values matched immediately before the run:

| File | SHA-256 |
| --- | --- |
| `main.py` | `80059df99177de37dd865ebc52c6c51a1104765039ed4e4843694ac9407c2975` |
| `core/make_wrapper.py` | `d2edf981cae52aa1c849aaaa160f1593e0c4f0e8fd61153015f54b6924d9962b` |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` |
| `templates/wrapper_sv.j2` | `4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3` |
| `internal/axi4lite_to_wishbone.sv` | `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` |

Fresh preflight read `MemAvailable: 26452516 kB` (at least 12 GiB required) and `/tmp` free `16153022464` bytes (at least 4 GiB required). Verilator was available at `/usr/bin/verilator`.

## One compile and short run

The only invocation was `python -m pytest -q -s --basetemp=/tmp/p4a-public-sv-optin-retry-pytest-VCssjl tests/test_p4a_axi4lite_public_sv_core_optin_runtime.py`. Pytest reported `1 failed in 5.35s` and exited 1. The test's one `-j1` Verilator compile succeeded. Peak compile process RSS was `399936 KiB`; measured scratch files occupied `864930` bytes. The subsequent short run exited 1 at simulation time `227000`, with this first mismatch:

```
[227000] %Fatal: tb.sv:27: Assertion failed in tb: AW acceptance or pre-W request mismatch
%Error: /tmp/p4a-public-sv-optin-mcw4r9e2/tb.sv:27: Verilog $stop
Aborting...
```

The failing condition at `tb.sv:27` covers `aw_count != 1`, `w_count != 0`, `core_cyc`, or `core_stb` when AW is accepted. The run did not print individual event or handshake counts, so this result does not identify which part of that condition failed. No second attempt or testbench change was made. The previous observer's uninitialized-capture diagnostic is retained in the historical report; this retry reached a different first mismatch.

This result leaves executable opt-in behavior unverified for the one generated SV core-only profile. It makes no claim about VHDL, Dual, other masks, errors, reset, general protocol behavior, or P2-B/P4-A closure.
