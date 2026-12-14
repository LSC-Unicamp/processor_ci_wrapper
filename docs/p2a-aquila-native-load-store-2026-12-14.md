# Aquila native load then store checkpoint

Foundation: Wrapper `489b4f4`. The new [fixture](../tests/fixtures/p2a_aquila_native_load_store_tb.sv)
has SHA-256 `b012cfea44f1db339d76bf234af64af11259db727c250c45ced02ddfe6653621`.
It reuses the exact private patched 27-source `SIMULATION` setup and two
include roots from the accepted [source receipt](p2a-aquila-json-observation-2026-12-14.json),
SHA-256 `65bd621e09d2e03f591ebb6ee3d8e6e57aa14980ea5bc1ca35f8d3f8662a0c90`.
All 27 copied source hashes matched before and after the run, including the
patched `aquila_top.v` SHA-256
`b758c16bfcd84c9dbaddf10564e04f5fe22bed6f9ad8fb27acc47e0afd2096d2`.
The pinned `/usr/bin/verilator` hash matched.

The instruction responder offers a 256-bit line whose low words encode
`lw x1, 0(x0)` (`0x00002083`), `sw x1, 4(x0)` (`0x00102223`), then NOPs.
The pinned `SIMULATION` top consumes only `M_IMEM_data_i[31:0]`, so the
responder presents the store in the low word for the fetch at address 4.
Separate instruction and data responders pulse their own `done` after a
sampled request. The data responder supplies `0x11223344` on a read. The
fixture requires a later write at address 4 with `rw=1`, `sel=f`, and that
same data word; it fails on missing, extra or mismatched data requests.

Preflight found 14,919,249,920 bytes MemAvailable and 7,864,893,440 bytes
free in `/tmp`, above the 12 GiB/4 GiB thresholds. The sole compile used
`/usr/bin/verilator --binary --timing -j 1 --Mdir
/tmp/p2a-aquila-load-store-smjdnig9/obj_dir --top-module
p2a_aquila_native_load_store_tb -DSIMULATION -Wno-fatal`, followed by the
pinned includes and 27 ordered sources and the fixture. It exited 0 after
5.688 seconds at 399,260 KiB peak process RSS. The sole short run exited 1
after 0.003 seconds at 4,312 KiB peak RSS. Both had 90-second caps. The
separate build root ended with 33 files totaling 1,772,175 bytes. There was
no retry.

The first mismatch was the missing store request at the 120-cycle bound:

```text
AQUILA_STORE_IMEM_REQUEST cycle=6 address=00000000
AQUILA_STORE_IMEM_RESPONSE cycle=7 address=00000000
AQUILA_STORE_IMEM_REQUEST cycle=8 address=00000004
AQUILA_STORE_IMEM_RESPONSE cycle=9 address=00000004
AQUILA_STORE_IMEM_REQUEST cycle=10 address=00000008
AQUILA_STORE_IMEM_RESPONSE cycle=11 address=00000008
AQUILA_STORE_DMEM_REQUEST cycle=12 index=1 address=00000000 rw=0 sel=f data=00000000
AQUILA_STORE_DMEM_RESPONSE cycle=13 index=1
AQUILA_STORE_RESULT imem_req=3 imem_rsp=3 dmem_req=1 dmem_rsp=1 first_addr=00000000 first_rw=0 first_sel=f second_addr=ffffffff second_rw=0 second_sel=0 second_data=00000000 max_imem_addr=00000008
[1195000] %Fatal: p2a_aquila_native_load_store_tb.sv:109: Assertion failed in p2a_aquila_native_load_store_tb: missing or extra native data request/response
```

Instruction encoding was independently decoded as a word load from address
0 and a word store of `x1` to address 4. The run did not establish why fetch
requests stopped after address 8 or whether the load response reached the
register file. The missing `uartboot.mem` warning also appeared in the
previous accepted native load run; the patched simulation path used the
independent instruction input. No AXI behavior, physical storage count,
architectural retirement or P2-A closure is inferred.

Raw command, output and GNU Time files remain under
`/tmp/p2a-aquila-load-store-smjdnig9`; its checkpoint JSON SHA-256 is
`c28517d89ed8ee96e450a14c34d38a51d3a29b93fc01ccae448635319cef7278`.
Compile stdout/stderr hashes are
`0a8d316f91e43a6de6c27cd6ec4bea2bd46ba8f54a322d443268ff59d079eb17` /
`c463cd59e0aa7554f7783c455656fb4fd3792bfd7026e0b5f3fe5d57b1e233c6`;
run stdout/stderr hashes are
`1dc64322de35f85c4b43a0d222b60d669a1bf8eeb87fcde8531ab1f12c5cbbab` /
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.
