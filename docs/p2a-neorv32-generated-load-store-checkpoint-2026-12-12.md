# Generated NEORV32 load/store checkpoint

Foundation `a4b00988be6afc01c47850376b40e54a90a9c5a6`. This is one bounded **real NEORV32 CPU through the public generated VHDL record opt-in** with independent instruction and data responders. The disposable config explicitly authored all 47 pinned typed actuals, the 13 exact record/clock/status/interrupt associations and the separate `captured_single_request_zero_error_v1` bridge policy. The raw `RV-Bench/config/cores/neorv32.json` was not edited (SHA-256 `ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87`). Preflight checked the ordered 20 source hashes, including CPU `2a87a5b55fad502828ba0d20e27629890c9814681223922d9ff1f04b1f3f8ee0` and package `16440c28c8d9f2757416d5d6ac78b60b752241a551c90a64cb9fa8629b310b8c`; generated wrapper SHA-256 `64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c` matched the earlier compile and first-fetch checkpoints. Only Wrapper's ordinary simulation validator was bypassed for this test's independently measured GHDL job; connection generation made no model call.

The instruction responder returned three raw RV32I words: `0x10000093` (`addi x1,x0,0x100`) at address `0`, `0x0000A103` (`lw x2,0(x1)`) at `4`, and `0x0020A223` (`sw x2,4(x1)`) at `8`, followed by NOP `0x00000013` for later sequential fetches. Each instruction request was checked as a read with byte select `1111`, held for two sampled rising edges before its own ACK, and served independently from data. The data responder delayed the word read at `0x100` for three stable samples and supplied `0x12345678`; it then observed a word write at `0x104` with byte select `1111` and the exact returned `0x12345678`, held for two samples before its ACK. That later store is the bounded executed-instruction effect: this CPU used the selected data response to form a following write. It does not establish broader ISA correctness.

| Independently observed event | GHDL simulation time |
| --- | --- |
| Instruction request/ACK at address `0`, word `10000093` | 35 / 66 ns |
| Instruction request/ACK at address `4`, word `0000A103` | 85 / 116 ns |
| Instruction request/ACK at address `8`, word `0020A223` | 135 / 166 ns |
| Data read request/ACK at address `0x100`, returned `12345678` | 165 / 206 ns |
| Instruction request/ACK at address `0xC`, NOP | 185 / 216 ns |
| Instruction request/ACK at address `0x10`, NOP | 235 / 266 ns |
| Data write request/ACK at address `0x104`, value `12345678` | 255 / 286 ns |

The terminal witness `NEORV32_LOAD_STORE_PASS read=00000100 write=00000104 value=12345678` was emitted at **286 ns**. The data write followed the read response; instruction prefetch overlapped data activity without a cross-role address or response in this bound. The first data request was checked to be a read, so an unsolicited early write would have failed. The test ends at the first write ACK and does not check later duplicates.

## Exact bounded job and limits

`python -m pytest -q -s tests/test_p2a_neorv32_generated_load_store.py` passed **1/1 on the first invocation** after `MemAvailable >=12 GiB` and `/tmp` free `>=4 GiB` preflight. The GHDL binary SHA-256 was `6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d`; bench SHA-256 was `98e1c4051728570e0873eed7cf1e1908406656e028512c52a43d585b03b6a7d9`.

| Private-root step | Exact GHDL argv form | Exit | GNU Time elapsed / peak RSS | Scratch after step |
| --- | --- | --- | --- | --- |
| Source analysis | `/usr/bin/ghdl -a --std=08 --work=neorv32` followed by all 20 absolute paths in `SOURCES` order | 0 | 0.02 s / 9,984 KiB | 7,045 bytes |
| Wrapper and bench analysis | `/usr/bin/ghdl -a --std=08 -P. /tmp/pytest-of-gabcro/pytest-168/test_pinned_generated_neorv32_0/generated/neorv32.vhd /tmp/pytest-of-gabcro/pytest-168/test_pinned_generated_neorv32_0/tb_neorv32_load_store.vhd` | 0 | 0.00 s / 7,980 KiB | 7,633 bytes |
| Elaboration | `/usr/bin/ghdl -e --std=08 -P. tb_neorv32_load_store` | 0 | 0.03 s / 12,328 KiB | 7,667 bytes |
| Run | `/usr/bin/ghdl -r --std=08 -P. tb_neorv32_load_store --stop-time=2300ns` | 0 | 0.06 s / 23,136 KiB | 11,127 bytes |

The exact argv arrays, raw stdout/stderr, time records, generated wrapper, bench, and machine-readable checkpoint remain under `/tmp/pytest-of-gabcro/pytest-168/test_pinned_generated_neorv32_0/`. GHDL also emitted four `NUMERIC_STD` metavalue warnings at time zero and two more at 105/225 ns; they are preserved and limit interpretation beyond the asserted ports/events. There was no first failing oracle.

The test does not establish a signature, general ISA compatibility, error/atomic/burst/lock/fence behavior, reset cancellation, full request fairness, CFG-02 job equality, or physical memory topology. No production source, raw config, or frozen ledger was changed here; P2-A/P2-B/P4-B remain Open pending their broader criteria.
