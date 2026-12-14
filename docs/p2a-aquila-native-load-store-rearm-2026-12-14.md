# Aquila native load/store responder rearm

Foundation: Wrapper `aee70be`. The earlier
[negative checkpoint](p2a-aquila-native-load-store-2026-12-14.md)
suppressed an instruction response whenever the requested address equaled
the last one answered. The corrected [fixture](../tests/fixtures/p2a_aquila_native_load_store_tb.sv)
(SHA-256 `8ef21eb4dff73facb5446897da9d7545885c181010324f96057d4acc1f649181`)
instead rearms after the prior `done` pulse and accepts a strobe even at
the same address. It retains the exact `lw x1,0(x0)` then `sw x1,4(x0)`
program, independent data responder and strict address, direction, byte
select and stored-data assertions. The only other fixture change adds
pre-edge diagnostics at cycles 9–18.

The build reused the private patched 27-source `SIMULATION` setup from the
accepted [source receipt](p2a-aquila-json-observation-2026-12-14.json)
(SHA-256 `65bd621e09d2e03f591ebb6ee3d8e6e57aa14980ea5bc1ca35f8d3f8662a0c90`).
All 27 copied source hashes matched before and after the run, including
patched `aquila_top.v` SHA-256
`b758c16bfcd84c9dbaddf10564e04f5fe22bed6f9ad8fb27acc47e0afd2096d2`.
The `/usr/bin/verilator` hash matched the receipt's tool pin.

Preflight found 14,860,259,328 bytes MemAvailable and 7,689,912,320 bytes
free in `/tmp`, above the 12 GiB/4 GiB launch thresholds. The sole
`verilator --binary --timing -j 1` build used the two pinned include roots,
27 ordered private sources, fixture and separate
`/tmp/p2a-aquila-load-store-rearm-zr6khxkw/obj_dir` root. It exited 0
in 5.640 seconds at 398,832 KiB peak process RSS. The sole short run
exited 0 in 0.003 seconds at 4,380 KiB peak RSS. Both subprocesses had
90-second caps; neither hit a cap. The root ended with 33 files totaling
1,783,648 bytes. There was no retry or first mismatch.

The decisive pre-edge observations were:

```text
cycle 12: imem_strobe=1 imem_addr=00000008 imem_done=0 pc=00000008 iS=0 dS=0 stall_instr=1 stall_data=1 exe_re=1 exe_we=0 dmem_strobe=1 dmem_addr=00000000 dmem_rw=0
cycle 13: imem_strobe=0 imem_addr=00000008 imem_done=1 pc=00000008 iS=1 dS=1 stall_instr=0 stall_data=0 data_ready=1 dmem_done=1
cycle 16: imem_strobe=1 imem_addr=00000010 imem_done=0 pc=00000010 iS=0 dS=0 stall_instr=1 stall_data=1 exe_re=0 exe_we=1 dmem_strobe=1 dmem_addr=00000004 dmem_rw=1 dmem_sel=f dmem_data=11223344
cycle 17: imem_strobe=0 imem_addr=00000010 imem_done=1 pc=00000010 iS=1 dS=1 stall_instr=0 stall_data=0 data_ready=1 dmem_done=1
AQUILA_STORE_RESULT imem_req=58 imem_rsp=57 dmem_req=2 dmem_rsp=2 first_addr=00000000 first_rw=0 first_sel=f second_addr=00000004 second_rw=1 second_sel=f second_data=11223344 max_imem_addr=000000e0
```

The cycle-12 repeated fetch at address 8 was the request that the old
address-only filter ignored. Answering it allowed the native data read to
complete and the later native store request to carry the supplied word.
The final instruction count includes one pending response at the bound.
The `uartboot.mem` warning persisted, but the pinned patched simulation
path used the independent instruction input. This is a native-source,
testbench-specific result; it does not establish AXI mapping, physical
storage count, general protocol behavior or P2-A closure.

Raw command, output and GNU Time files remain under
`/tmp/p2a-aquila-load-store-rearm-zr6khxkw`. Its checkpoint JSON SHA-256 is
`bf7ee50a9f0fd7c5a81ab0fb497d99497b2c784998510742369e194c553a3263`.
Compile stdout/stderr hashes are
`59a2b467133c379eea0691ad82c1ce85103d45f311b88083105b030f50a201ca` /
`c463cd59e0aa7554f7783c455656fb4fd3792bfd7026e0b5f3fe5d57b1e233c6`;
run stdout/stderr hashes are
`923a0142ce0055b4be4e66c7dbd1d1850c7b0363bd94a1a77aec817ecdd6f2c5` /
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.
