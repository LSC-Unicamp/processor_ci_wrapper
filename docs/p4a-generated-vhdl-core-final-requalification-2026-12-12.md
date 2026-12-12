# Generated VHDL core requalification — 2026-12-12

Base Wrapper `85c5dfd`. Only the stale `main.py` and `core/make_wrapper.py` SHA-256 pins were changed in the three existing tests. Their fixture text, assertions, and oracles are unchanged. Source inspection of the latest production diff shows a pinned T02x-only read-only instruction option; omitted AXI-Lite fixture metadata does not select it. The current source hashes are `2160643b2e105e878f3c70162b3e9f3933e9d4c5c21ef819708909e9c1b32b77` for `main.py` and `7740a203d23383675c6f0a95dc23d8459394c4d141696890b3833dded1812d6c` for `core/make_wrapper.py`. The other three pins in each test still match their prior values.

One initial pytest invocation of the core smoke stopped at source preflight before GHDL because the copied `main.py` digest had one extra `b`. The pin was corrected and all 15 pinned file comparisons across the three tests were checked independently before execution. No HDL build occurred in that failed preflight.

The three GHDL cases then ran once each, serially, in their tests' separate `/tmp` roots. Before each launch, MemAvailable was 24,079,412 / 24,223,112 / 24,008,156 KiB and `/tmp` free space was 15,654,508 / 15,654,636 / 15,647,164 KiB, respectively. GHDL was invoked by each test with `-a --std=08` for the pinned adapter, synthetic core, generated wrapper, and testbench, followed by `-e --std=08 tb` and a bounded `-r --std=08 tb` run.

| Existing focused case | Result | GHDL analysis peak RSS | Build-root scratch |
| --- | --- | ---: | ---: |
| `test_generated_vhdl_core_only_smoke` | Pass: analysis, elaboration, short generated-wrapper smoke | 7,656 KiB | 8,947 bytes |
| `test_public_vhdl_true_generated_wrapper_compiles_and_runs_once` | Pass: public true opt-in generated-wrapper smoke | 7,756 KiB | 9,009 bytes |
| `test_public_vhdl_active_generated_wrapper_once` | Pass: `GENERATED_VHDL_ACTIVE_PASS`, exact `PROCESSOR_AXI_DONE aw=1 w=1 b=1 ar=1 r=1` | 7,960 KiB | 14,341 bytes |

The active case's analysis argv was `/usr/bin/time -f %M -o /tmp/p4a-public-vhdl-active-lhx2ulww/rss-kib.txt /usr/bin/ghdl -a --std=08 /home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-vhdl-core-final-requalification/internal/axi4lite_to_wishbone.vhd /tmp/p4a-public-vhdl-active-lhx2ulww/source/fixture_core.vhd /tmp/p4a-public-vhdl-active-lhx2ulww/output/fixture.vhd /tmp/p4a-public-vhdl-active-lhx2ulww/tb.vhd`. Python syntax and staged diff checks passed. This requalifies only the selected test profiles; P2-B and P4-A remain Open.
