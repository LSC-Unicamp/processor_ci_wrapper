# Generated SV source-pin requalification at Wrapper `85c5dfd`

This checkpoint updates only the exact `main.py` and `core/make_wrapper.py` SHA-256 pins in four existing generated-wrapper tests. The final source hashes are `2160643b2e105e878f3c70162b3e9f3933e9d4c5c21ef819708909e9c1b32b77` and `7740a203d23383675c6f0a95dc23d8459394c4d141696890b3833dded1812d6c`. The pinned `core/bus_defines.py`, `templates/wrapper_sv.j2`, and SV adapter hashes did not change. No testbench stimulus, assertion, expected output, or production source was edited.

Source review before requalification compared the final tip with the previous generated-SV foundation. The later `main.py` changes are an opt-in VHDL split-image route and a pinned T02x read-only instruction route; the later `core/make_wrapper.py` changes are in the T02x VHDL renderer. The preceding SV dual opt-in route is selected only by authored true metadata. The four tests still use their original selected modes and oracles.

Each focused executable test was invoked once, serially, with its own private `/tmp` build root and `verilator --binary --timing --Wno-fatal -j 1 -DSIMULATION`. Launch preflight exceeded 12 GiB MemAvailable and 4 GiB free `/tmp` (first check: 24,267,092 KiB available memory and 15,655,136 KiB free `/tmp`). All four runs passed:

| Focused test | Result | Peak compile RSS | Final scratch |
| --- | --- | ---: | ---: |
| `test_p4a_axi4lite_generated_sv_core_smoke.py` | generated core smoke pass | 398,824 KiB | 800,633 bytes |
| `test_p4a_axi4lite_generated_sv_dual_smoke.py` | generated dual idle smoke pass | 399,544 KiB | 810,971 bytes |
| `test_p4a_axi4lite_generated_sv_legacy_behavior.py` | legacy AW at cycle 2, WB launch 3 before W at 8, ACK 10, BVALID 11 | 398,268 KiB | 844,732 bytes |
| `test_p4a_axi4lite_public_sv_dual_active.py` | independent core/data write and delayed-ACK pass | 399,660 KiB | 910,916 bytes |

The legacy result preserves its negative boundary: an early Wishbone launch before W acceptance. The active dual result exercises one selected 32-bit write per adapter. These finite runs do not qualify reads on both dual buses, error/reset behavior, other topology or broad AXI4-Lite compliance. P2-B and P4-A remain Open; F03x remains simulation-only.
