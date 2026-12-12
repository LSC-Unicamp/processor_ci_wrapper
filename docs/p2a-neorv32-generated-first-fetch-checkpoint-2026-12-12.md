# Generated NEORV32 first-fetch checkpoint

Foundation `9c3f3a9623ca5b64bb1f0667042bb64b7e84df0a`. This is one bounded **real selected CPU plus generated wrapper** GHDL check, distinct from the prior bridge-only synthetic request fixture. The disposable config explicitly authors the pinned 47 typed generic actuals, 13 record/clock/status/interrupt associations, `interface.neorv32_record_binding_opt_in: true`, and `neorv32_bridge_policy: "captured_single_request_zero_error_v1"`. The raw `RV-Bench/config/cores/neorv32.json` remains unchanged, SHA-256 `ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87`. Preflight verified the 20 selected source hashes in order against the pinned NEORV32 inventory, with CPU/package SHA-256 values `2a87a5b55fad502828ba0d20e27629890c9814681223922d9ff1f04b1f3f8ee0` and `16440c28c8d9f2757416d5d6ac78b60b752241a551c90a64cb9fa8629b310b8c`. The public route rendered without a model; only its ordinary simulation validator was bypassed so this test could run its own measured GHDL job. The generated wrapper SHA-256 `64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c` matches the earlier compile-only checkpoint.

An independent instruction responder held active-low reset over two rising edges, waited for the first scalar instruction request at address `0x00000000` with `we=0`, byte enable `1111`, and no data request, then held ACK low through three stable sampled rising edges. It returned the single known RV32I NOP word `0x00000013` and asserted ACK for the next rising edge. The generated bridge withdrew `core_cyc/core_stb` at that ACK, and the responder emitted `NEORV32_FIRST_FETCH_ACCEPTED addr=00000000 nop=00000013 held=3` at **76 ns**. The CPU then issued a second scalar instruction request at `0x00000004`, witnessed as `NEORV32_SECOND_FETCH addr=00000004` at **95 ns**. The second request was observed but not ACKed. No data transaction occurred in this bound. This proves limited fetch progression through the generated wrapper and response path; it does not prove instruction retirement or a signature.

## Exact bounded job

`python -m pytest -q -s tests/test_p2a_neorv32_first_fetch.py` passed **1/1 on the first invocation**, after `MemAvailable >=12 GiB` and `/tmp` free `>=4 GiB` preflight. The GHDL binary SHA-256 was `6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d`. The VHDL testbench SHA-256 was `c679447b2275407b7e51ca144d04e65a582a7ddb48246fde5093e8bd2042e871`.

| Private-root step | Exact GHDL argv form | Exit | GNU Time elapsed / peak RSS | Scratch after step |
| --- | --- | --- | --- | --- |
| Source analysis | `/usr/bin/ghdl -a --std=08 --work=neorv32` followed by all 20 absolute source paths in `SOURCES` order | 0 | 0.02 s / 9,948 KiB | 7,045 bytes |
| Wrapper and bench analysis | `/usr/bin/ghdl -a --std=08 -P. /tmp/pytest-of-gabcro/pytest-166/test_pinned_generated_neorv32_0/generated/neorv32.vhd /tmp/pytest-of-gabcro/pytest-166/test_pinned_generated_neorv32_0/tb_neorv32_first_fetch.vhd` | 0 | 0.00 s / 7,944 KiB | 7,636 bytes |
| Elaboration | `/usr/bin/ghdl -e --std=08 -P. tb_neorv32_first_fetch` | 0 | 0.03 s / 12,836 KiB | 7,670 bytes |
| Run | `/usr/bin/ghdl -r --std=08 -P. tb_neorv32_first_fetch --stop-time=1400ns` | 0 | 0.06 s / 23,472 KiB | 8,965 bytes |

The simulation finished at 95 ns. GHDL printed four `NUMERIC_STD` metavalue warnings at time zero before the reset-driven witness; they did not stop this bounded run and are preserved. Exact argv, raw stdout/stderr, time files, wrapper, bench and machine-readable checkpoint remain at `/tmp/pytest-of-gabcro/pytest-166/test_pinned_generated_neorv32_0/`.

No production source or raw config was edited in this task. The second request had no response, and the fixture does not test the data bus, atomic/fence/error behavior, program retirement, ISA compatibility, signature, CFG-02 job equality, or physical memory topology. P2-A/P2-B/P4-B remain Open.
