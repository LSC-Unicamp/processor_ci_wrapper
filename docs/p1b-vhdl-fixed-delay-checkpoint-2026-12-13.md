# P1-B VHDL fixed-delay responder checkpoint

The VHDL bundled `Memory` now accepts `ACK_DELAY_CYCLES : natural := 0`.
Zero selects its historical combinational ACK, asynchronous read and
edge-write path. A positive value selects one captured classic Wishbone
request: capture at the first rising edge, hold its address/data/direction,
raise ACK before the completion edge, commit one write at that edge, and
cancel without ACK/write when `cyc_i` or `stb_i` withdraws. This is a fixed
delay, 32-bit, one-outstanding-request profile. It does not implement seeded
wait selection or a reset port.

One focused GHDL 6.0.0 analysis/elaboration/run checked the default and a
two-cycle selected instance. Default write/read completed immediately. The
selected instance completed one delayed write and read, suppressed ACK and
the write after withdrawal, then read back the original value; exact sampled
response counts were default 2 and delayed 3. Command:

```sh
python3 -m pytest -q tests/test_memory_vhdl_response_delay.py
```

Result: **1 passed in 0.09 s**. A source-adjacent T02x requalification
passed three focused selected bundled-memory, receipt and patched delayed-read
cases in `0.39 s`. The existing VHDL strict-address regression passed on the
edited source in `0.19 s`. GHDL SHA-256 was
`6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d`;
the selected source SHA-256 is
`9834489eaf0bb54782d567e6a51928d4bc5aba5827a4a7f2d0675f74d3d9600e`.
The delayed fixture SHA-256 is
`342cb7e0a1c6f6e87aeaab4e1883a0a6ab6670826062615fa3b49e5adbdff08b`.
Each HDL invocation passed the 12 GiB `MemAvailable` and 4 GiB free `/tmp`
launch gates. Python syntax and staged diff checks passed.

The T02x bundled-sink admission pins the exact current `memory.vhd` bytes;
its expected hash and directly stale current-source test assertions were
updated after review. `core/hdl_process.py` now hashes to
`b428c315fa99ac6a3685f28032b1e8843e9323ed037f8383b2ea41f6c15a58dd`.
Historical receipts and frozen reconstruction hashes were not changed.
Unrelated old `main.py` source pins in several P4-A/P4-C/P0-C tests already
fail on the unchanged foundation; this increment did not reclassify them.

P1-B remains Open for seeded per-port waits, broader subword/width and
verified real backing topology. No frozen checklist or ledger criterion
changed, and this result does not qualify a core or all supported VHDL jobs.
