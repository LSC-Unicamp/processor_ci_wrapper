# NEORV32 record bridge delayed-ACK checkpoint

This is a separate follow-up to the [generated-wrapper analysis checkpoint](p2a-neorv32-explicit-record-binding-checkpoint-2026-12-12.md) at commit `8b4f5a1fe650de825b6b7b52eb166832ef1e2a70`. It compiles and runs the exact production `render_record_bridge()` text in a disposable VHDL harness with the pinned `neorv32_package.bus_req_t` and `bus_rsp_t`. It does not instantiate or execute the CPU. The earlier generated wrapper was analyzed, not run.

The harness independently drives one instruction **read** (`addr=0x20`, byte enable `1111`) and one data **write** (`addr=0x44`, data `0xA1B2C3D4`, byte enable `0101`) as single-cycle record `stb` pulses. It withholds both external ACKs for two sampled rising edges, then ACKs instruction with `0x11223344` while data remains pending, then ACKs data later with `0x55667788`. It asserts scalar `cyc/stb`, address/data/mask stability through the delay, one registered all-known `ack/data/err=0` response on the correct record for each role, and zero bounded duplicate responses. The final process witness was `NEORV32_BRIDGE_PASS core_samples=2 data_samples=3 core_rsp=1 data_rsp=1` at **76 ns**. The earlier pure opt-in suite rejects swapped role mappings before rendering; this runtime harness does not compile a swapped role.

The exact package SHA-256 is `16440c28c8d9f2757416d5d6ac78b60b752241a551c90a64cb9fa8629b310b8c`, generated bench SHA-256 `cd3900566649e2a2608f4e27da5a70f5f3725301c545d9dbefb06f142eb9bfed`, and `/usr/bin/ghdl` SHA-256 `6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d`. The executable check was `python -m pytest -q -s tests/test_p2a_neorv32_record_bridge_runtime.py`; it passed **1/1** on the first invocation after resource preflight. GNU Time and scratch measurements are:

| Call | Exact GHDL argv | Exit | Elapsed / peak RSS | Scratch after call |
| --- | --- | --- | --- | --- |
| Package analysis | `/usr/bin/ghdl -a --std=08 --work=neorv32 /home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32/rtl/core/neorv32_package.vhd` | 0 | 0.00 s / 7,612 KiB | 9,429 bytes |
| Bridge bench analysis | `/usr/bin/ghdl -a --std=08 -P. /tmp/pytest-of-gabcro/pytest-165/test_independent_instruction_r0/tb_neorv32_bridge.vhd` | 0 | 0.00 s / 7,964 KiB | 10,371 bytes |
| Bench elaboration | `/usr/bin/ghdl -e --std=08 -P. tb_neorv32_bridge` | 0 | 0.01 s / 8,856 KiB | 10,755 bytes |
| Bench run | `/usr/bin/ghdl -r --std=08 -P. tb_neorv32_bridge --stop-time=200ns` | 0 | 0.02 s / 13,644 KiB | 11,283 bytes |

Raw stdout/stderr, times, argv and bench are retained at `/tmp/pytest-of-gabcro/pytest-165/test_independent_instruction_r0/`. The run verifies the two bridge channels' selected request/response timing under this single synthetic sequence. It does not qualify metadata, atomic/burst/lock/fence behavior, error propagation, cancellation/reset during a pending request, real CPU progress, signature, ISA, external memory topology, or split-image behavior. P2-A, P2-B and P4-B stay Open.
